"""Export only manifest-verified encrypted editorial overlays from a Git tree.

No private keys, decryption, raw archive HTML, or public Pages input.
"""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED

PIN = '9e0c9bc6f5650a63f8ba0b9510d1e0181f44a94b72e809d683a6add608575ca5'
SOURCE_ID = r'(?:\d{1,20}|local-[0-9a-f]{64})'
PATH = re.compile(r'editorial/(batch-(' + SOURCE_ID + r')(?:-[a-z0-9-]+)?)/(manifest\.json|editorial-packets\.cms)')
SHA = re.compile(r'[0-9a-f]{64}')
OID = bytes.fromhex('060b2a864886f70d0109100117')
MAX_MANIFEST = 1024*1024
MAX_CIPHER = 32*1024*1024
MAX_TOTAL = 128*1024*1024

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def validate(manifest, cipher, run):
    if (not isinstance(run,str) or not re.fullmatch(SOURCE_ID,run) or
        manifest.get('version') != 1 or manifest.get('sourceRun') != run or
        manifest.get('storage') != 'authenticated-encrypted-editorial-packets' or
        manifest.get('recipientSha256') != PIN or
        manifest.get('publicFullTranslationsAdded') != 0):
        raise ValueError('Unexpected editorial manifest')
    # A directly recovered package is bound to its content hash, never assigned
    # a fabricated GitHub Actions run. Numeric historical run IDs stay valid.
    if run.startswith('local-') and (
            manifest.get('sourceType') != 'direct-archive-recovery' or
            manifest.get('sourceSha256') != run.removeprefix('local-')):
        raise ValueError('Direct editorial source binding mismatch')
    if not SHA.fullmatch(manifest.get('zipSha256','')):
        raise ValueError('Invalid plaintext archive hash')
    if manifest.get('ciphertextBytes') != len(cipher) or manifest.get('ciphertextSha256') != digest(cipher):
        raise ValueError('Editorial ciphertext mismatch')
    if not cipher.startswith(b'\x30') or OID not in cipher[:32]:
        raise ValueError('Not a CMS authenticated envelope')
    pages=manifest.get('pages')
    if not isinstance(pages,list) or not pages:
        raise ValueError('Missing editorial page metadata')
    ids=set()
    for page in pages:
        pid=page.get('id')
        if not isinstance(pid,str) or not re.fullmatch(r'[0-9a-f]{24}',pid) or pid in ids:
            raise ValueError('Invalid or duplicate page ID')
        ids.add(pid)
        if page.get('sourceRun') != run or page.get('publication') != 'private-editorial-prepared':
            raise ValueError('Unexpected editorial page status')
        if any(not SHA.fullmatch(page.get(k,'')) for k in ('rawSha256','cleanSha256','translatedSha256')):
            raise ValueError('Invalid page hash')
        if type(page.get('nodes')) is not int or page['nodes']<0:
            raise ValueError('Invalid node count')
        if type(page.get('additionalTextNodes',0)) is not int or page.get('additionalTextNodes',0)<0:
            raise ValueError('Invalid additional text node count')
        if type(page.get('additionalAttributeNodes',0)) is not int or page.get('additionalAttributeNodes',0)<0:
            raise ValueError('Invalid additional attribute node count')
        for k in ('joinedLabelGroups','joinedLabelContinuationNodes'):
            if type(page.get(k,0)) is not int or not 0<=page.get(k,0)<=page['nodes']:
                raise ValueError('Invalid joined label count')
        if page.get('joinedLabelGroups',0)!=page.get('joinedLabelContinuationNodes',0):
            raise ValueError('Invalid two-part label counts')
    return {'pages':len(pages),'nodes':sum(p['nodes'] for p in pages),'ciphertextSha256':digest(cipher),'ciphertextBytes':len(cipher)}

def _archive_row(folder, run, parts):
    if set(parts) != {'manifest.json','editorial-packets.cms'}:
        raise ValueError('Incomplete editorial bundle '+folder)
    if not 0 < len(parts['manifest.json']) <= MAX_MANIFEST or not 0 < len(parts['editorial-packets.cms']) <= MAX_CIPHER:
        raise ValueError('Editorial export size limit')
    return {'folder':folder,'sourceRun':run,**validate(json.loads(parts['manifest.json']),parts['editorial-packets.cms'],run)}


def _write(output, groups, metadata):
    """Emit complete, verified pairs only. No overwrite or partial replacement."""
    if output.exists():
        raise ValueError('Use a new archive output')
    if not groups:
        raise ValueError('No encrypted editorial bundles in input')
    payload={}; records=[]; total=0
    for folder,(run,parts) in sorted(groups.items()):
        records.append(_archive_row(folder,run,parts))
        for name,raw in parts.items():
            total+=len(raw)
            if total>MAX_TOTAL:raise ValueError('Editorial export size limit')
            payload['editorial/'+folder+'/'+name]=raw
    index={'version':1,'status':'encrypted-editorial-only',**metadata,'bundles':records}
    payload['index.json']=(json.dumps(index,ensure_ascii=False,indent=2)+'\n').encode()
    if len(payload['index.json'])>MAX_MANIFEST:
        raise ValueError('Editorial index size limit')
    with ZipFile(output,'x',ZIP_STORED) as z:
        for name,raw in sorted(payload.items()):
            # Fixed ZIP metadata makes an unchanged export reproducible.
            from zipfile import ZipInfo
            info=ZipInfo(name,(1980,1,1,0,0,0))
            info.create_system=3;info.external_attr=0o100600<<16;info.compress_type=ZIP_STORED
            z.writestr(info,raw)
    return index


def _insert(groups, folder, run, parts):
    """Identical copies collapse; a divergent immutable folder is an error."""
    entry=(run,parts)
    if folder in groups and groups[folder]!=entry:
        raise ValueError('Conflicting editorial bundle '+folder)
    groups[folder]=entry


def export(repo, ref, output, additional_refs=()):
    if output.exists():
        raise ValueError('Use a new archive output')
    def git(*args):
        return subprocess.check_output(['git','-C',str(repo),*args])
    groups={}; commits=[]; total=0
    for candidate in (ref,*additional_refs):
        commit=git('rev-parse','--verify',candidate+'^{commit}').decode().strip()
        if not re.fullmatch(r'[0-9a-f]{40}',commit):
            raise ValueError('Unexpected commit ID')
        if commit in commits:continue
        commits.append(commit)
        entries=git('ls-tree','-r','-z','--full-tree',commit,'--','editorial').split(b'\0')
        found={}
        for entry in entries:
            if not entry:continue
            header,path=entry.decode('utf-8').split('\t',1)
            mode,kind,blob=header.split()
            match=PATH.fullmatch(path)
            if not match or mode!='100644' or kind!='blob' or not re.fullmatch(r'[0-9a-f]{40}',blob):
                raise ValueError('Unexpected non-editorial or unsafe tree entry')
            folder,run,filename=match.groups()
            group=found.setdefault(folder,{'run':run,'files':{}})
            if filename in group['files']:raise ValueError('Duplicate editorial tree path')
            group['files'][filename]=blob
        for folder,g in sorted(found.items()):
            # A half-pair on either tree cannot be repaired using another tree.
            if set(g['files'])!={'manifest.json','editorial-packets.cms'}:
                raise ValueError('Incomplete editorial bundle '+folder)
            parts={}
            for filename,blob in g['files'].items():
                size=int(git('cat-file','-s',blob))
                maximum=MAX_MANIFEST if filename=='manifest.json' else MAX_CIPHER
                if size<1 or size>maximum or total+size>MAX_TOTAL:
                    raise ValueError('Editorial export size limit')
                raw=git('cat-file','blob',blob)
                if len(raw)!=size:raise ValueError('Git blob size changed')
                total+=size;parts[filename]=raw
            _archive_row(folder,g['run'],parts)
            _insert(groups,folder,g['run'],parts)
    metadata={'checkpointCommit':commits[0]}
    if len(commits)>1:metadata['additionalCommits']=commits[1:]
    return _write(output,groups,metadata)


def merge_exports(exports,output):
    """Offline union of existing encrypted exports; never decrypt or publish."""
    if output.exists():raise ValueError('Use a new archive output')
    groups={}; sources=[]; total=0
    for path in exports:
        if path.stat().st_size>MAX_TOTAL+MAX_MANIFEST:
            raise ValueError('Editorial input size limit')
        sources.append(digest(path.read_bytes()))
        with ZipFile(path) as z:
            infos=z.infolist()
            if len(infos)!=len({i.filename for i in infos}):
                raise ValueError('Duplicate editorial export members')
            if sum(i.file_size for i in infos)>MAX_TOTAL+MAX_MANIFEST:
                raise ValueError('Editorial input size limit')
            if 'index.json' not in z.namelist() or not 0<z.getinfo('index.json').file_size<=MAX_MANIFEST:
                raise ValueError('Missing or oversized editorial index')
            index=json.loads(z.read('index.json'))
            if index.get('version')!=1 or index.get('status')!='encrypted-editorial-only' or not isinstance(index.get('bundles'),list):
                raise ValueError('Invalid export index')
            expected={'index.json'}
            for row in index['bundles']:
                folder=row['folder'];run=row['sourceRun']
                prefix='editorial/'+folder+'/'
                match=PATH.fullmatch(prefix+'manifest.json')
                if not match or match[2]!=run:
                    raise ValueError('Invalid overlay folder')
                parts={}
                for name,limit in (('manifest.json',MAX_MANIFEST),('editorial-packets.cms',MAX_CIPHER)):
                    key=prefix+name
                    if key in expected or key not in z.namelist():
                        raise ValueError('Missing or duplicate overlay pair')
                    expected.add(key)
                    size=z.getinfo(key).file_size
                    if not 0<size<=limit or total+size>MAX_TOTAL:
                        raise ValueError('Editorial input size limit')
                    raw=z.read(key)
                    if len(raw)!=size:raise ValueError('Editorial member size changed')
                    total+=size;parts[name]=raw
                verified=_archive_row(folder,run,parts)
                if any(row.get(k)!=v for k,v in verified.items()):
                    raise ValueError('Overlay index counts or hashes differ')
                _insert(groups,folder,run,parts)
            if set(z.namelist())!=expected:raise ValueError('Unexpected export entries')
    return _write(output,groups,{'inputExportSha256':sources})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',type=Path,default=Path('.'))
    p.add_argument('--ref')
    p.add_argument('--additional-ref',action='append',default=[])
    p.add_argument('--merge-export',type=Path,action='append',default=[])
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if bool(a.ref)==bool(a.merge_export) or (a.merge_export and a.additional_ref):
        p.error('Choose --ref (optional --additional-ref), or one or more --merge-export files')
    index=merge_exports(a.merge_export,a.output) if a.merge_export else export(a.repo,a.ref,a.output,a.additional_ref)
    print('Encrypted bundles:',len(index['bundles']),'; pages:',sum(x['pages'] for x in index['bundles']))
if __name__=='__main__':main()
