"""One-command fetch, clean, translation packets and local ZIP. No network upload by default."""
import argparse,subprocess,sys,zipfile,datetime,json
from pathlib import Path
from dom_translation import packet
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['notice','portal','fans','registry','url'],default='notice',nargs='?');p.add_argument('url',nargs='?');p.add_argument('--max-requests',type=int,default=120);p.add_argument('--depth',type=int,default=1);p.add_argument('--delay',type=float,default=2.5);a=p.parse_args()
    ids=['444'] if a.mode=='notice' else ['213','283','296','298','300','302','304','306','308','310','312','313','307','309','311','314','214','215','188','444'] if a.mode=='portal' else []
    flags=[v for rid in ids for v in ('--id',rid)]
    if a.mode=='fans':flags=['--fans']
    if a.mode=='registry':flags=['--registry']
    if a.mode=='url':
        if not a.url:p.error('URL required')
        flags=[a.url]
    output=ROOT/'raw_import'
    if a.mode=='notice':a.depth=0
    subprocess.run([sys.executable,str(ROOT/'scripts/fetch_wayback_site.py'),*flags,'--output',str(output),'--depth',str(a.depth),'--max-requests',str(a.max_requests),'--delay',str(a.delay)],check=True)
    subprocess.run([sys.executable,str(ROOT/'scripts/clean_wayback_html.py'),str(output)],check=True)
    htmls=list(output.glob('*/clean/pages/*.html'))
    if not htmls:raise SystemExit('No HTML retrieved; inspect manifests and retry later. No ZIP created.')
    for html in htmls:
        path=html.parent.parent/'translation-packets'/(html.stem+'.json');path.parent.mkdir(exist_ok=True)
        current=packet(html)
        if path.exists():
            old=json.loads(path.read_text(encoding='utf-8'))
            if old.get('sha256')==current['sha256']:continue
            backup=path.with_name(path.stem+'-'+str(old.get('sha256','unknown'))[:12]+'.json')
            if not backup.exists():path.rename(backup)
        path.write_text(json.dumps(current,ensure_ascii=False,indent=2),encoding='utf-8')
    name='raw_import-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.zip'
    archive=ROOT/name
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(output.rglob('*')):
            if path.is_file() and not path.is_symlink():z.write(path,path.relative_to(ROOT))
    print('PACKAGE:',archive,'HTML pages:',len(htmls),'(not translated)')
if __name__=='__main__':main()
