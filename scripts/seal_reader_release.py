"""Seal a verified private review ZIP for the browser. Needs cryptography locally.
Usage: python scripts/seal_reader_release.py REVIEW.zip data/reader-public.pem NEW_DIRECTORY [data/archive-catalog.json]
Never supply or commit a private key to this script. Only ciphertext + manifest are produced.
"""
import base64,hashlib,json,os,re,sys,zipfile
from pathlib import Path
from publish_reader_release import validate_release,review_zip_metadata,verify_catalog_binding
# Even a maximum-size ZIP plus its GCM tag fits within the existing 512-part
# bound. Previously published 192 KiB chunks remain valid for the reader.
CHUNK=512*1024
def seal(src,pub,out,catalog=None):
    # Inspecting release bounds does not require the optional local sealer dependency.
    from cryptography.hazmat.primitives import hashes,serialization
    from cryptography.hazmat.primitives.asymmetric import padding,rsa
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    src,pub,out=map(Path,(src,pub,out))
    raw=src.read_bytes()
    metadata=review_zip_metadata(raw)
    if catalog is not None:verify_catalog_binding(metadata,json.loads(Path(catalog).read_text(encoding='utf-8')))
    key=serialization.load_pem_public_key(pub.read_bytes())
    if not isinstance(key,rsa.RSAPublicKey) or key.key_size!=3072:raise ValueError('Invalid public key')
    aes=AESGCM.generate_key(bit_length=256);nonce=os.urandom(12)
    cipher=AESGCM(aes).encrypt(nonce,raw,None)
    wrap=key.encrypt(aes,padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None))
    enc=lambda b:base64.b64encode(b).decode()
    sha=lambda b:hashlib.sha256(b).hexdigest()
    manifest=dict(version=1,algorithm='RSA-OAEP-3072-SHA256+A256GCM',zipSha256=sha(raw),zipBytes=len(raw),ciphertextSha256=sha(cipher),ciphertextBytes=len(cipher),wrappedKey=enc(wrap),nonce=enc(nonce),filename=src.name,pages=metadata['pages'],translated=metadata['translated'],parts=[])
    out.mkdir(parents=True,exist_ok=False)
    for i in range(0,len(cipher),CHUNK):
        b=cipher[i:i+CHUNK];name=f'part-{i//CHUNK:03d}.bin'
        (out/name).write_bytes(b);manifest['parts'].append(dict(file=name,bytes=len(b),sha256=sha(b)))
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    validate_release(out)
    print('Encrypted release:',manifest['translated'],'/',manifest['pages'],manifest['zipSha256'])
if __name__=='__main__':seal(*sys.argv[1:])
