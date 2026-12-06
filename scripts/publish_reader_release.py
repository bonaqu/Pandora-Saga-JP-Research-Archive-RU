"""Verify encrypted reader assets before copying only ciphertext into Pages."""
import base64,hashlib,io,json,re,shutil,zipfile
from pathlib import Path
LIMIT=128*1024*1024
UNCOMPRESSED_LIMIT=256*1024*1024
def digest(b):return hashlib.sha256(b).hexdigest()
def valid_sha(v):return isinstance(v,str) and re.fullmatch(r'[0-9a-f]{64}',v)
def validate_release(folder):
    folder=Path(folder)
    m=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
    assert m['version']==1 and m['algorithm']=='RSA-OAEP-3072-SHA256+A256GCM'
    assert valid_sha(m['zipSha256']) and valid_sha(m['ciphertextSha256'])
    assert type(m['zipBytes']) is int and 22<=m['zipBytes']<=LIMIT and m['ciphertextBytes']==m['zipBytes']+16
    assert re.fullmatch(r'Pandora-Saga-RU-Private-Review-[a-zA-Z0-9-]+\.zip',m['filename'])
    assert type(m['pages']) is int and type(m['translated']) is int and 0<=m['translated']<=m['pages']<=10000 and m['pages']>0
    assert len(base64.b64decode(m['wrappedKey'],validate=True))==384 and len(base64.b64decode(m['nonce'],validate=True))==12
    assert 1<=len(m['parts'])<=512
    h=hashlib.sha256();total=0;names={'manifest.json'}
    for i,p in enumerate(m['parts']):
        assert p['file']==f'part-{i:03d}.bin' and type(p['bytes']) is int and 0<p['bytes']<=1024*1024 and valid_sha(p['sha256'])
        f=folder/p['file'];assert f.is_file() and not f.is_symlink() and f.stat().st_size==p['bytes']
        raw=f.read_bytes();assert digest(raw)==p['sha256']
        h.update(raw);total+=len(raw);names.add(p['file'])
    assert {p.name for p in folder.iterdir()}==names
    assert total==m['ciphertextBytes'] and h.hexdigest()==m['ciphertextSha256']
    return m
def publish(folder,output):
    m=validate_release(folder)
    shutil.copytree(folder,output)
    return m

PAGE=re.compile(r'raw_import/[a-zA-Z0-9._-]+/clean/pages/[0-9a-f]{24}\.html')
ASSET=re.compile(r'raw_import/[a-zA-Z0-9._-]+/clean/assets/(?:[0-9a-f]{24}\.(?:jpg|jpeg|png|gif|webp|ico|css|woff|woff2)|missing\.svg)')
STATES={'translated','no-compatible-edition','conflicting-compatible-editions'}
def review_zip_metadata(raw):
    """Check the same archive inventory, sizes and page hashes as the browser before sealing."""
    if not 22<=len(raw)<=LIMIT:raise ValueError('ZIP size limit')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members=z.infolist()
        if not 1<=len(members)<=10000 or sum(i.file_size for i in members)>UNCOMPRESSED_LIMIT:
            raise ValueError('ZIP inventory limit')
        names=set();htmls=set()
        for i in members:
            n=i.filename
            if (n in names or i.file_size>16*1024*1024 or i.compress_type not in (0,8) or i.flag_bits & ~0x0806
                or not (n in ('review-manifest.json','OPEN-PRIVATE-REVIEW.html') or PAGE.fullmatch(n) or ASSET.fullmatch(n))):
                raise ValueError('Invalid ZIP entry: '+n)
            names.add(n)
            if PAGE.fullmatch(n):htmls.add(n)
        if 'review-manifest.json' not in names or z.testzip() is not None:raise ValueError('Invalid ZIP integrity')
        manifest=json.loads(z.read('review-manifest.json'))
        if manifest.get('version')!=1 or manifest.get('status')!='private-review-only':raise ValueError('Not a review ZIP')
        pages=manifest.get('pages')
        if not isinstance(pages,list) or not pages:raise ValueError('Missing review pages')
        seen=set();ids=set();translated=0
        for p in pages:
            n=p.get('path','')
            if n not in htmls or n in seen or not isinstance(p.get('title'),str) or not isinstance(p.get('scope'),str) or p.get('status') not in STATES or not valid_sha(p.get('outputSha256')) or digest(z.read(n))!=p['outputSha256']:
                raise ValueError('Invalid review page')
            pid=Path(n).stem
            if pid in ids:raise ValueError('Ambiguous review page ID')
            seen.add(n);ids.add(pid);translated+=p['status']=='translated'
        if seen!=htmls:raise ValueError('Review manifest does not match HTML inventory')
    return {'zipSha256':digest(raw),'pages':len(seen),'translated':translated}

def verify_catalog_binding(release,catalog):
    """Never advertise a different review than the one the browser can open."""
    pages=catalog.get('pages')
    if not isinstance(pages,list) or release.get('zipSha256')!=catalog.get('reviewSha256'):
        raise ValueError('Reader release and archive catalog SHA-256 mismatch; publish both in one PR')
    if release.get('pages')!=len(pages) or release.get('translated')!=sum(p.get('status')=='translated' for p in pages):
        raise ValueError('Reader release and archive catalog page count mismatch')
