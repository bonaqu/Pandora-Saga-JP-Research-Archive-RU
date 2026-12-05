"""Fetch, clean, package. Recovery mode makes no Wayback requests."""
import argparse,subprocess,sys,zipfile,datetime,json,shutil
from pathlib import Path
from dom_translation import packet
from clean_wayback_html import clean_site
ROOT=Path(__file__).resolve().parents[1]
def recover(output,archive,shared_by_folder=None,shared_pages_by_folder=None):
    folders=sorted(x.parent for x in output.glob('*/manifest.json'))
    if not folders:raise SystemExit('No cached import manifests found')
    reports=[];selected={};page_count=0
    for folder in folders:
        try:
            clean=clean_site(folder,(shared_by_folder or {}).get(folder),(shared_pages_by_folder or {}).get(folder))
            manifest=json.loads((clean/'clean-manifest.json').read_text(encoding='utf-8'))
            files=[x['path'] for x in manifest['files']]
            packets={}
            for rel in files:
                if not rel.startswith('pages/') or not rel.endswith('.html'):continue
                html=clean/rel;current=packet(html);name=html.stem+'.json'
                # Recover previous completed packets by exact hash even after a locked swap.
                candidates=[folder/'clean/translation-packets'/name,clean/'translation-packets'/name]
                candidates+=sorted(folder.glob('clean-stage-*/translation-packets/'+name))
                for oldpath in candidates:
                    if oldpath.is_file():
                        old=json.loads(oldpath.read_text(encoding='utf-8'))
                        if old.get('sha256')==current['sha256']:
                            current=old;break
                packets[name]=current
            selected[folder]=(clean,files,packets);page_count+=len(packets)
            reports.append({'site':folder.name,'status':'cleaned','pages':len(packets),'files':len(files),'generation':clean.name})
        except Exception as e:
            reports.append({'site':folder.name,'status':'raw-only','error':str(e)})
            print(folder.name,'cleanup failed, packaging raw anyway:',e,flush=True)
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for folder in folders:
            prefix='raw_import/'+folder.name+'/'
            z.write(folder/'manifest.json',prefix+'manifest.json')
            for path in sorted((folder/'raw').rglob('*')):
                if path.is_file() and not path.is_symlink():z.write(path,prefix+'raw/'+path.relative_to(folder/'raw').as_posix())
            if folder in selected:
                clean,files,packets=selected[folder]
                for rel in dict.fromkeys(['assets/missing.svg','clean-manifest.json',*files]):
                    z.write(clean/rel,prefix+'clean/'+rel)
                for name,p in packets.items():
                    z.writestr(prefix+'clean/translation-packets/'+name,json.dumps(p,ensure_ascii=False,indent=2))
        z.writestr('raw_import/recovery-report.json',json.dumps({'sites':reports,'cleanPages':page_count},ensure_ascii=False,indent=2))
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:raise ValueError('ZIP integrity failure')
    print('PACKAGE:',archive,'HTML pages:',page_count,'(not translated); raw-only sites:',sum(x['status']=='raw-only' for x in reports),flush=True)
    return reports
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['notice','portal','fans','registry','url','recover'],default='notice',nargs='?');p.add_argument('url',nargs='?');p.add_argument('--max-requests',type=int,default=120);p.add_argument('--depth',type=int,default=1);p.add_argument('--delay',type=float,default=2.5);a=p.parse_args()
    ids=['444'] if a.mode=='notice' else ['213','283','296','298','300','302','304','306','308','310','312','313','307','309','311','314','214','215','188','444'] if a.mode=='portal' else []
    flags=[v for rid in ids for v in ('--id',rid)]
    if a.mode=='fans':flags=['--fans','--skip-known-404','--root-first','--max-pages','8','--max-assets','30']
    if a.mode=='registry':flags=['--registry','--skip-known-404','--root-first','--max-pages','8','--max-assets','30']
    if a.mode=='url':
        if not a.url:p.error('URL required')
        flags=[a.url]
    output=ROOT/'raw_import'
    if a.mode=='notice':a.depth=0
    if a.mode!='recover':
        rc=subprocess.run([sys.executable,str(ROOT/'scripts/fetch_wayback_site.py'),*flags,'--output',str(output),'--depth',str(a.depth),'--max-requests',str(a.max_requests),'--delay',str(a.delay)]).returncode
        if rc:print('Fetch ended with status',rc,'; packaging existing files',flush=True)
    name='raw_import-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.zip'
    recover(output,ROOT/name)
if __name__=='__main__':main()
