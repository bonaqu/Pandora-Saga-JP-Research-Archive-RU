"""Seal a verified private review ZIP for the browser. Needs cryptography locally.
Usage: python scripts/seal_reader_release.py REVIEW.zip data/reader-public.pem NEW_DIRECTORY
Never supply or commit a private key to this script. Only ciphertext + manifest are produced.
"""
import base64,hashlib,json,os,re,sys,zipfile
from pathlib import Path
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import padding,rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from publish_reader_release import validate_release
def seal(src,pub,out):
    src,pub,out=map(Path,(src,pub,out))
    raw=src.read_bytes()
    if not 22<=len(raw)<=64*1024*1024:raise ValueError('ZIP size limit')
    with zipfile.ZipFile(src) as z:
        if z.testzip() is not None:raise ValueError('Damaged ZIP')
        m=json.loads(z.read('review-manifest.json'))
        if m['version']!=1 or m['status']!='private-review-only':raise ValueError('Not a review ZIP')
        for p in m['pages']:
            if not re.fullmatch(r'raw_import/[a-zA-Z0-9._-]+/clean/pages/[0-9a-f]{24}\.html',p['path']) or hashlib.sha256(z.read(p['path'])).hexdigest()!=p['outputSha256']:raise ValueError('Invalid review page')
    key=serialization.load_pem_public_key(pub.read_bytes())
    if not isinstance(key,rsa.RSAPublicKey) or key.key_size!=3072:raise ValueError('Invalid public key')
    aes=AESGCM.generate_key(bit_length=256);nonce=os.urandom(12)
    cipher=AESGCM(aes).encrypt(nonce,raw,None)
    wrap=key.encrypt(aes,padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None))
    enc=lambda b:base64.b64encode(b).decode()
    sha=lambda b:hashlib.sha256(b).hexdigest()
    manifest=dict(version=1,algorithm='RSA-OAEP-3072-SHA256+A256GCM',zipSha256=sha(raw),zipBytes=len(raw),ciphertextSha256=sha(cipher),ciphertextBytes=len(cipher),wrappedKey=enc(wrap),nonce=enc(nonce),filename=src.name,pages=len(m['pages']),translated=sum(p['status']=='translated' for p in m['pages']),parts=[])
    out.mkdir(parents=True,exist_ok=False)
    for i in range(0,len(cipher),192*1024):
        b=cipher[i:i+192*1024];name=f'part-{i//(192*1024):03d}.bin'
        (out/name).write_bytes(b);manifest['parts'].append(dict(file=name,bytes=len(b),sha256=sha(b)))
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    validate_release(out)
    print('Encrypted release:',manifest['translated'],'/',manifest['pages'],manifest['zipSha256'])
if __name__=='__main__':seal(*sys.argv[1:])
