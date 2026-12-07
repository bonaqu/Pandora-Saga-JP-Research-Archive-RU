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

def export(repo, ref, output):
    if output.exists():
        raise ValueError('Use a new archive output')
    def git(*args):
        return subprocess.check_output(['git','-C',str(repo),*args])
    commit=git('rev-parse','--verify',ref+'^{commit}').decode().strip()
    if not re.fullmatch(r'[0-9a-f]{40}',commit):
        raise ValueError('Unexpected commit ID')
    entries=git('ls-tree','-r','-z','--full-tree',commit,'--','editorial').split(b'\0')
    groups={}
    for entry in entries:
        if not entry:continue
        header,path=entry.decode('utf-8').split('\t',1)
        mode,kind,blob=header.split()
        match=PATH.fullmatch(path)
        if not match or mode!='100644' or kind!='blob' or not re.fullmatch(r'[0-9a-f]{40}',blob):
            raise ValueError('Unexpected non-editorial or unsafe tree entry')
        folder,run,filename=match.groups()
        group=groups.setdefault(folder,{'run':run,'files':{}})
        if filename in group['files']:raise ValueError('Duplicate editorial tree path')
        group['files'][filename]=blob
    if not groups:raise ValueError('No encrypted editorial bundles in tree')
    total=0; payload={}; records=[]
    for folder,g in sorted(groups.items()):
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
        manifest=json.loads(parts['manifest.json'])
        row=validate(manifest,parts['editorial-packets.cms'],g['run'])
        records.append({'folder':folder,'sourceRun':g['run'],**row})
        for name,raw in parts.items():payload['editorial/'+folder+'/'+name]=raw
    index={'version':1,'status':'encrypted-editorial-only','checkpointCommit':commit,'bundles':records}
    payload['index.json']=(json.dumps(index,ensure_ascii=False,indent=2)+'\n').encode()
    with ZipFile(output,'x',ZIP_STORED) as z:
        for name,raw in sorted(payload.items()):z.writestr(name,raw)
    return index

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',type=Path,default=Path('.'))
    p.add_argument('--ref',required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    index=export(a.repo,a.ref,a.output)
    print('Encrypted bundles:',len(index['bundles']),'; pages:',sum(x['pages'] for x in index['bundles']))
if __name__=='__main__':main()
