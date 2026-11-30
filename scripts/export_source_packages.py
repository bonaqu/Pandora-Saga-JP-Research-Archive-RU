"""Export retained encrypted source packages from Git; restore only locally.

No raw HTML, private key or Pages input is read by the export command.
The restore command verifies and decrypts with a locally held recipient key.
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_STORED
from seal_wayback import PIN, ALGORITHM, CHUNK, fingerprint, unseal

SHA=re.compile(r'[0-9a-f]{64}')
RUN=re.compile(r'\d{1,20}')
PATH=re.compile(r'imports/run-(\d{1,20})/(manifest\.json|package\.cms\.part\d{4})')
OID=bytes.fromhex('060b2a864886f70d0109100117')
MAX_MANIFEST=1024*1024
MAX_TOTAL=256*1024*1024
FIELDS={'version','runId','algorithm','recipientSha256','ciphertextSha256','ciphertextBytes','zipSha256','parts'}

def digest(raw):return hashlib.sha256(raw).hexdigest()

def validate_bundle(run,files,read,write):
    """Check exact manifest and part inventory, then stream verified bytes."""
    if not RUN.fullmatch(run) or 'manifest.json' not in files:raise ValueError('Invalid source bundle')
    raw=read('manifest.json',MAX_MANIFEST)
    m=json.loads(raw)
    if (set(m)!=FIELDS or m['version']!=1 or m['runId']!=run or
        m['algorithm']!=ALGORITHM or m['recipientSha256']!=PIN or
        any(not SHA.fullmatch(m[k]) for k in ('ciphertextSha256','zipSha256'))):
        raise ValueError('Unexpected source manifest')
    if type(m['ciphertextBytes']) is not int or not 1<=m['ciphertextBytes']<=MAX_TOTAL:
        raise ValueError('Invalid ciphertext size')
    parts=m['parts']
    if not isinstance(parts,list) or not parts or len(parts)>MAX_TOTAL//CHUNK+1:
        raise ValueError('Invalid parts count')
    names={'manifest.json'}
    joined=hashlib.sha256();size=0
    write('manifest.json',raw)
    for i,rec in enumerate(parts):
        name=f'package.cms.part{i:04d}'
        if (set(rec)!={'file','bytes','sha256'} or rec['file']!=name or
            type(rec['bytes']) is not int or not 1<=rec['bytes']<=CHUNK or
            not SHA.fullmatch(rec['sha256']) or name not in files):
            raise ValueError('Invalid encrypted part metadata')
        if i<len(parts)-1 and rec['bytes']!=CHUNK:raise ValueError('Unexpected part split')
        names.add(name)
        data=read(name,CHUNK)
        if len(data)!=rec['bytes'] or digest(data)!=rec['sha256']:
            raise ValueError('Damaged encrypted part')
        if i==0 and (not data.startswith(b'\x30') or OID not in data[:32]):
            raise ValueError('Not a CMS authenticated envelope')
        size+=len(data);joined.update(data)
        write(name,data)
    if names!=set(files) or size!=m['ciphertextBytes'] or joined.hexdigest()!=m['ciphertextSha256']:
        raise ValueError('Unexpected part inventory or ciphertext hash')
    return {'runId':run,'parts':len(parts),'ciphertextBytes':size,'ciphertextSha256':m['ciphertextSha256'],'zipSha256':m['zipSha256']}

def export(repo,ref,output,expected=None,runs=None):
    if output.exists():raise ValueError('Use a new archive output')
    def git(*args):return subprocess.check_output(['git','-C',str(repo),*args])
    commit=git('rev-parse','--verify',ref+'^{commit}').decode().strip()
    if not re.fullmatch(r'[0-9a-f]{40}',commit):raise ValueError('Invalid checkpoint commit')
    groups={}
    for e in git('ls-tree','-r','-z','--full-tree',commit,'--','imports').split(b'\0'):
        if not e:continue
        header,path=e.decode('utf-8').split('\t',1)
        mode,kind,blob=header.split();match=PATH.fullmatch(path)
        if not match or mode!='100644' or kind!='blob' or not re.fullmatch(r'[0-9a-f]{40}',blob):
            raise ValueError('Unexpected or unsafe source tree entry')
        run,name=match.groups()
        g=groups.setdefault(run,{})
        if name in g:raise ValueError('Duplicate tree path')
        g[name]=blob
    if not groups:raise ValueError('No encrypted source packages')
    if expected is not None and (not isinstance(expected,list) or any(not isinstance(x,str) or not RUN.fullmatch(x) for x in expected) or len(set(expected))!=len(expected) or not set(expected)<=set(groups)):
        raise ValueError('Expected source package missing or invalid')
    if runs:
        if len(set(runs))!=len(runs) or not set(runs)<=set(groups):raise ValueError('Requested source package missing or duplicate')
        groups={run:groups[run] for run in runs}
    total=0;rows=[]
    with TemporaryDirectory(prefix='source-export-',dir=output.parent) as td:
        tmp=Path(td)/'export.zip'
        with ZipFile(tmp,'x',ZIP_STORED) as z:
            for run,g in sorted(groups.items()):
                def read(name,maximum):
                    nonlocal total
                    size=int(git('cat-file','-s',g[name]))
                    if not 1<=size<=maximum or total+size>MAX_TOTAL:raise ValueError('Source export size limit')
                    raw=git('cat-file','blob',g[name])
                    if len(raw)!=size:raise ValueError('Git blob size changed')
                    total+=size
                    return raw
                rows.append(validate_bundle(run,g,read,lambda name,data:z.writestr(f'imports/run-{run}/{name}',data)))
            index={'version':1,'status':'encrypted-source-only','checkpointCommit':commit,'bundles':rows}
            z.writestr('index.json',json.dumps(index,ensure_ascii=False,indent=2)+'\n')
        with output.open('xb') as dest,tmp.open('rb') as src:shutil.copyfileobj(src,dest)
    return index

def restore(archive,cert,secret,output):
    # GitHub Actions downloads wrap the exported ZIP in a one-member ZIP.
    # Accept both forms without extracting arbitrary paths or nested wrappers.
    if output.exists():raise ValueError('Use a new private output directory')
    if fingerprint(cert)!=PIN:raise ValueError('Wrong pinned recipient')
    with ZipFile(archive) as outer:
        if outer.namelist()==['source-recovery.zip']:
            info=outer.getinfo('source-recovery.zip')
            if not 1<=info.file_size<=MAX_TOTAL+MAX_MANIFEST*2:
                raise ValueError('Wrapped source export size limit')
            with TemporaryDirectory(prefix='source-wrapper-',dir=output.parent) as td:
                inner=Path(td)/'source-recovery.zip'
                with outer.open(info) as src,inner.open('xb') as dest:shutil.copyfileobj(src,dest)
                return restore_inner(inner,cert,secret,output)
    return restore_inner(archive,cert,secret,output)

def restore_inner(archive,cert,secret,output):
    if output.exists():raise ValueError('Use a new private output directory')
    if fingerprint(cert)!=PIN:raise ValueError('Wrong pinned recipient')
    with TemporaryDirectory(prefix='source-restore-',dir=output.parent) as td,ZipFile(archive) as z:
        stage=Path(td);clear=stage/'clear';clear.mkdir()
        infos=z.infolist();names={i.filename for i in infos}
        if len(names)!=len(infos) or sum(i.file_size for i in infos)>MAX_TOTAL+MAX_MANIFEST:
            raise ValueError('Unsafe source export inventory')
        groups={}
        for i in infos:
            if i.filename=='index.json':continue
            match=PATH.fullmatch(i.filename)
            if not match:raise ValueError('Unexpected source export path')
            run,name=match.groups();groups.setdefault(run,set()).add(name)
        def read_path(path,maximum):
            info=z.getinfo(path)
            if not 1<=info.file_size<=maximum:raise ValueError('Source member size limit')
            return z.read(info)
        index=json.loads(read_path('index.json',MAX_MANIFEST))
        if (set(index)!={'version','status','checkpointCommit','bundles'} or index['version']!=1 or
            index['status']!='encrypted-source-only' or not re.fullmatch(r'[0-9a-f]{40}',index['checkpointCommit'])):
            raise ValueError('Invalid source export index')
        records=index['bundles']
        if not records or len(records)!=len(groups) or {r['runId'] for r in records}!=set(groups):
            raise ValueError('Source export index differs from inventory')
        for record in records:
            run=record['runId'];folder=stage/('run-'+run);folder.mkdir()
            checked=validate_bundle(run,groups[run],lambda name,limit:read_path(f'imports/run-{run}/{name}',limit),lambda name,data:(folder/name).write_bytes(data))
            if record!=checked:raise ValueError('Source export index hash differs')
            unseal(folder,cert,secret,clear/(run+'.zip'))
        if output.exists():raise ValueError('Private destination appeared')
        clear.rename(output)
    return index

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='mode',required=True)
    e=sub.add_parser('export');e.add_argument('--repo',type=Path,default=Path('.'));e.add_argument('--ref',required=True);e.add_argument('--output',type=Path,required=True);e.add_argument('--expected',type=Path);e.add_argument('--run',action='append')
    r=sub.add_parser('restore')
    for name in ('archive','cert','secret','output'):r.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    index=export(a.repo,a.ref,a.output,json.loads(a.expected.read_text())['sourceRunIds'] if a.expected else None,a.run) if a.mode=='export' else restore(a.archive,a.cert,a.secret,a.output)
    print('Verified source packages:',len(index['bundles']),'; ciphertext bytes:',sum(x['ciphertextBytes'] for x in index['bundles']))
if __name__=='__main__':main()
