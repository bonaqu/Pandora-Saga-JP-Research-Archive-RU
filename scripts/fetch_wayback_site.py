"""Bounded local Wayback downloader; never follows redirects to historical live sites."""
import argparse, csv, json, time, urllib.error, urllib.request
from collections import deque
from pathlib import Path
from urllib.parse import quote, urlsplit
from import_common import *

ROOT=Path(__file__).resolve().parents[1]
class StopImport(Exception):pass
class ArchiveRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if urlsplit(newurl).hostname!=ARCHIVE or urlsplit(newurl).scheme!='https':
            raise ValueError('redirect outside HTTPS Wayback blocked')
        _,actual=snapshot_parts(newurl)
        if actual and excluded_source(actual):raise ValueError('redirect to excluded source blocked before request')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

class Fetcher:
    max_year='2020'
    def __init__(self,delay,timeout,max_bytes,limit):
        self.opener=urllib.request.build_opener(ArchiveRedirect())
        self.delay=delay;self.timeout=timeout;self.max_bytes=max_bytes;self.limit=limit;self.requests=0;self.last=0
    def get(self,url):
        if self.requests>=self.limit:raise StopImport('request budget reached')
        if urlsplit(url).hostname!=ARCHIVE or urlsplit(url).scheme!='https':raise ValueError('not HTTPS Wayback')
        _,target=snapshot_parts(url)
        if target and excluded_source(target):raise ValueError('excluded source')
        time.sleep(max(0,self.delay-(time.monotonic()-self.last)))
        self.last=time.monotonic();self.requests+=1
        req=urllib.request.Request(url,headers={'User-Agent':'PandoraSagaLocalArchive/1.0 (personal historical import)'})
        try:
            with self.opener.open(req,timeout=self.timeout) as res:
                raw=res.read(self.max_bytes+1)
                if len(raw)>self.max_bytes:raise ValueError('file exceeds byte limit')
                stamp,actual=snapshot_parts(res.geturl())
                if not stamp or not actual or not '2007'<=stamp[:4]<=self.max_year:raise ValueError('nonhistorical replay')
                return raw,res.headers.get_content_type(),res.headers.get_content_charset(),res.geturl(),stamp,actual
        except urllib.error.HTTPError as e:
            if e.code in (403,429,503):
                raise StopImport(f'HTTP {e.code}; stopped, retry later; Retry-After={e.headers.get("Retry-After","not specified")}') from e
            raise
def seeds(args):
    with (ROOT/'data/sources.csv').open(encoding='utf-8-sig',newline='') as h:rows=list(csv.DictReader(h))
    with (ROOT/'data/sources-extra.csv').open(encoding='utf-8-sig',newline='') as h:rows+=list(csv.DictReader(h))
    records={r['id']:r for r in rows}
    evidence={x['id']:x.get('snapshot',{}) for x in json.loads((ROOT/'data/archive-evidence.json').read_text(encoding='utf-8'))['results']}
    ids=list(args.ids)
    if args.fans:ids.extend(x['id'] for x in json.loads((ROOT/'data/registered-fansites.json').read_text(encoding='utf-8'))['sites'])
    if args.registry:ids.extend(records)
    out=list(args.urls)
    for rid in dict.fromkeys(ids):
        if rid not in records:raise ValueError('unknown source ID '+rid)
        ss=evidence.get(rid,{})
        if ss.get('available') and '2007'<=ss.get('timestamp','')[:4]<='2020':out.append(ss['url'])
        else:out.append(records[rid]['url'])
    if not out:out=[evidence['444']['url']]
    return list(dict.fromkeys(out))
def save_manifest(folder,m):
    p=folder/'manifest.json';tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(p)
def run(args,fetcher):
    output=Path(args.output).resolve();output.mkdir(parents=True,exist_ok=True)
    groups={}
    for seed in seeds(args):
        stamp,url=snapshot_parts(seed)
        if not url or excluded(url) or excluded_source(url):continue
        stamp=stamp or args.date
        if not '2007'<=stamp[:4]<='2020':continue
        groups.setdefault(site_name(url),[]).append((url,stamp))
    stop=None
    # Visit seed pages across all sites before spending the budget on child pages.
    phases=[True,False] if getattr(args,'root_first',False) else [False]
    for roots_only in phases:
      if stop:break
      for name,group in groups.items():
          folder=output/name;folder.mkdir(exist_ok=True);(folder/'raw').mkdir(exist_ok=True)
          p=folder/'manifest.json'
          m=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {'version':1,'scope':scope(group[0][0]),'records':{}}
          q=deque((u,'page',0,stamp) for u,stamp in group);seen=set();pages=assets=0
          try:
              while q:
                  url,kind,depth,stamp=q.popleft()
                  if url in seen or excluded(url) or excluded_source(url) or not permitted_resource(url,group[0][0],kind):continue
                  seen.add(url)
                  rec=m['records'].get(url,{})
                  if getattr(args,'skip_known_404',False) and rec.get('status')=='unresolved' and ('HTTP Error 404' in rec.get('error','') or 'nonhistorical replay' in rec.get('error','')):continue
                  if rec.get('status')!='downloaded':
                      if kind=='page':
                          if pages>=args.max_pages:continue
                          pages+=1
                      else:
                          if assets>=args.max_assets:continue
                          assets+=1
                  if rec.get('status')=='downloaded':
                      raw=safe_file(folder,rec['raw']).read_bytes()
                      if digest(raw)!=rec['sha256']:raise ValueError('cached file hash mismatch '+url)
                      fmt=rec['format'];actual=rec['actual'];date=rec['timestamp'];charset=rec.get('charset')
                  else:
                      try:
                          replay='https://web.archive.org/web/'+stamp+'id_/'+quote(url,safe=":/?&=;%+,$!~*'()@[]")
                          raw,mime,charset,final,date,actual=fetcher.get(replay)
                          if not permitted_resource(actual,group[0][0],kind):raise ValueError('redirect to another site')
                          fmt,ext=classify(raw,mime,url,kind)
                          if not ext:raise ValueError(fmt)
                          rel='raw/'+key(url)+'.bin';safe_file(folder,rel).write_bytes(raw)
                          clean=('pages/' if fmt=='html' else 'assets/')+key(url)+ext if fmt in ('html','css','image','font') else None
                          rec={'status':'downloaded','requested':url,'actual':actual,'timestamp':date,'replay':final,'mime':mime,'charset':charset,'format':fmt,'raw':rel,'clean':clean,'bytes':len(raw),'sha256':digest(raw)}
                          m['records'][url]=rec
                          print(f'{name}: {kind} {fmt} {url}',flush=True)
                      except StopImport:raise
                      except Exception as e:
                          m['records'][url]={'status':'unresolved','error':str(e)}
                          print('Unavailable:',url,str(e),flush=True);continue
                  try:
                      if fmt=='html':
                          soup,enc=parse(raw,charset)
                          rec['encoding']=enc
                          for u,k in links(soup,actual):
                              if not roots_only and (k=='asset' or depth<args.depth):q.append((u,k,depth+(k=='page'),date))
                      elif fmt=='css':
                          css,enc=decode(raw,charset);rec['encoding']=enc
                          for v in css_refs(css):
                              u=original(v,actual)
                              if not roots_only and not excluded(u):q.append((u,'asset',depth,date))
                  except (UnicodeError,ValueError) as e:
                      rec['parseError']=str(e)
                      print('Manual review required:',url,str(e),flush=True)
                  save_manifest(folder,m)
          except StopImport as e:
              stop=str(e)
          finally:save_manifest(folder,m)
          if stop:break
    print('Requests:',fetcher.requests,'Output:',output,flush=True)
    if stop:print('Stopped safely:',stop,flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('urls',nargs='*');p.add_argument('--id',dest='ids',action='append',default=[])
    p.add_argument('--fans',action='store_true');p.add_argument('--registry',action='store_true')
    p.add_argument('--skip-known-404',action='store_true');p.add_argument('--root-first',action='store_true')
    p.add_argument('--date',default='20101128');p.add_argument('--output',default=str(ROOT/'raw_import'))
    p.add_argument('--depth',type=int,default=2);p.add_argument('--max-pages',type=int,default=25)
    p.add_argument('--max-assets',type=int,default=100);p.add_argument('--max-requests',type=int,default=150)
    p.add_argument('--delay',type=float,default=2.5);p.add_argument('--timeout',type=float,default=20)
    p.add_argument('--max-file-mib',type=int,default=10)
    args=p.parse_args()
    if args.delay<2 or args.depth<0 or min(args.max_pages,args.max_assets,args.max_requests,args.max_file_mib)<=0 or not re.fullmatch(r'\d{8}',args.date):p.error('invalid budget/date; delay must be >=2 seconds')
    run(args,Fetcher(args.delay,args.timeout,args.max_file_mib*1024*1024,args.max_requests))
if __name__=='__main__':main()
