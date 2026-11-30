"""CMS authenticated encryption for source packages in a public GitHub repository.

Only a public recipient certificate is required for sealing. Private keys must
never be committed, logged, or passed as an Actions secret to this public workflow.
"""
import argparse,hashlib,json,re,subprocess,tempfile,zipfile
from pathlib import Path
from retain_private_wayback import mark_retained
PIN='9e0c9bc6f5650a63f8ba0b9510d1e0181f44a94b72e809d683a6add608575ca5'
ALGORITHM='CMS AuthEnvelopedData AES-256-GCM; RSA-3072 OAEP SHA-256'
CHUNK=32*1024*1024
def digest_file(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def fingerprint(cert):
    if b'PRIVATE KEY' in cert.read_bytes():raise ValueError('recipient must contain only public certificate')
    der=subprocess.check_output(['openssl','x509','-in',str(cert),'-outform','DER'])
    return hashlib.sha256(der).hexdigest()
def seal(package,cert,out,run_id,pin=PIN,chunk=CHUNK):
    if not re.fullmatch(r'\d+',run_id):raise ValueError('invalid run ID')
    fp=fingerprint(cert)
    if fp!=pin:raise ValueError('recipient certificate fingerprint mismatch')
    with zipfile.ZipFile(package) as z:
        if z.testzip() is not None:raise ValueError('invalid source ZIP')
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as td:
        cms=Path(td)/'package.cms'
        subprocess.run(['openssl','cms','-encrypt','-binary','-aes-256-gcm','-in',str(package),'-outform','DER','-out',str(cms),'-recip',str(cert),'-keyopt','rsa_padding_mode:oaep','-keyopt','rsa_oaep_md:sha256'],check=True)
        parts=[]
        with cms.open('rb') as h:
            n=0
            while True:
                b=h.read(chunk)
                if not b:break
                name=f'package.cms.part{n:04d}';p=out/name;p.write_bytes(b)
                parts.append({'file':name,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()});n+=1
        m={'version':1,'runId':run_id,'algorithm':ALGORITHM,'recipientSha256':fp,'ciphertextSha256':digest_file(cms),'ciphertextBytes':cms.stat().st_size,'zipSha256':digest_file(package),'parts':parts}
    (out/'manifest.json').write_text(json.dumps(m,indent=2),encoding='utf-8')
    return m
def unseal(folder,cert,key,out):
    m=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
    if m['version']!=1 or m['recipientSha256']!=fingerprint(cert):raise ValueError('wrong recipient')
    if out.exists():raise ValueError('refusing to overwrite output')
    with tempfile.TemporaryDirectory() as td:
        cms=Path(td)/'package.cms';clear=Path(td)/'package.zip'
        with cms.open('wb') as h:
            for i,rec in enumerate(m['parts']):
                if rec['file']!=f'package.cms.part{i:04d}':raise ValueError('unexpected part name/order')
                p=folder/rec['file']
                if not p.is_file() or p.stat().st_size!=rec['bytes'] or digest_file(p)!=rec['sha256']:raise ValueError('damaged encrypted part')
                with p.open('rb') as b:
                    for data in iter(lambda:b.read(1024*1024),b''):h.write(data)
        if cms.stat().st_size!=m['ciphertextBytes'] or digest_file(cms)!=m['ciphertextSha256']:raise ValueError('ciphertext hash mismatch')
        subprocess.run(['openssl','cms','-decrypt','-binary','-inform','DER','-in',str(cms),'-recip',str(cert),'-inkey',str(key),'-out',str(clear)],check=True)
        if digest_file(clear)!=m['zipSha256']:raise ValueError('plaintext hash mismatch')
        with zipfile.ZipFile(clear) as z:
            if z.testzip() is not None:raise ValueError('decrypted ZIP failed integrity')
        import shutil
        shutil.copyfile(clear,out)
def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='mode',required=True)
    s=sub.add_parser('seal')
    for k in ('package','cert','output','state','report'):s.add_argument('--'+k,type=Path,required=True)
    s.add_argument('--run-id',required=True)
    u=sub.add_parser('unseal')
    for k in ('folder','cert','key','output'):u.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    if a.mode=='unseal':unseal(a.folder,a.cert,a.key,a.output);return
    if not a.package.is_file():print('No source package produced');return
    m=seal(a.package,a.cert,a.output,a.run_id)
    mark_retained(a.state,a.report,a.run_id)
    report=json.loads(a.report.read_text(encoding='utf-8'));report.update(storage='authenticated-encrypted-cms',sealedRun=a.run_id,sealedParts=len(m['parts']),sealedBytes=m['ciphertextBytes'],recipientSha256=m['recipientSha256'])
    a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('SEALED',a.run_id,m['ciphertextBytes'],'bytes',len(m['parts']),'parts',flush=True)
if __name__=='__main__':main()
