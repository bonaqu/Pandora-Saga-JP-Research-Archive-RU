"""Verify encrypted reader assets before copying only ciphertext into Pages."""
import base64,hashlib,json,re,shutil
from pathlib import Path
LIMIT=64*1024*1024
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
