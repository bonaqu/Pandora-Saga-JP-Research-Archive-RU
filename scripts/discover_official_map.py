"""Extract only link and asset metadata from the historical official site; never publish raw HTML."""
import json,re,time,urllib.request,urllib.parse
from html.parser import HTMLParser
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
def fetch(url,cap=3000000):
    req=urllib.request.Request(url,headers={'User-Agent':'PandoraSagaResearchArchive/1.0'})
    with urllib.request.urlopen(req,timeout=22) as r:
        if urllib.parse.urlsplit(r.geturl()).hostname not in ('archive.org','web.archive.org'):raise ValueError('unexpected host')
        raw=r.read(cap+1); charset=r.headers.get_content_charset(); final=r.geturl()
    if len(raw)>cap:raise ValueError('size limit')
    candidates=[]
    for enc in dict.fromkeys([charset,'utf-8','cp932','euc_jp','shift_jis']):
        if not enc:continue
        try:
            s=raw.decode(enc);score=s.count('\ufffd')*100+sum(s.count(c) for c in ('Ã','Â','縺','譁','�'))*3
            candidates.append((score,enc,s))
        except (UnicodeError,LookupError):pass
    if not candidates:raise ValueError('unable to decode without replacement')
    _,enc,s=min(candidates,key=lambda x:x[0]);return s,final,enc
def unwrap(url,base):
    full=urllib.parse.urljoin(base,url)
    m=re.match(r'https?://web\.archive\.org/web/\d{4,14}[a-z_]*(?:/)(https?://.+)',full)
    if m:return m.group(1)
    if urllib.parse.urlsplit(full).hostname=='web.archive.org':return ''
    return full if urllib.parse.urlsplit(full).scheme in ('http','https') else ''
class Scan(HTMLParser):
    def __init__(self):super().__init__();self.a=None;self.links=[];self.assets=[];self.title='';self.intitle=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='title':self.intitle=True
        if tag=='a':self.a=[a.get('href',''),'']
        if tag in ('img','link','script','source','video','audio','object','embed'):
            u=a.get('src') or a.get('href') or a.get('data')
            if u:self.assets.append((tag,u,a.get('alt','')[:100]))
            if tag=='img' and self.a:self.a[1]+=a.get('alt','')
    def handle_data(self,d):
        if self.intitle:self.title+=d
        if self.a:self.a[1]+=d
    def handle_endtag(self,tag):
        if tag=='title':self.intitle=False
        if tag=='a' and self.a:self.links.append(self.a);self.a=None
def inspect(id,url):
    try:
        s,final,enc=fetch(url);p=Scan();p.feed(s); links={}; external={};assets={}
        for href,title in p.links:
            dest=unwrap(href,final)
            if not dest:continue
            host=urllib.parse.urlsplit(dest).hostname or ''
            title=' '.join(title.split())[:100]
            if host in ('pandorasaga.com','www.pandorasaga.com'):
                links[dest]=title
            elif host not in ('archive.org','web.archive.org') and not re.search(r'login|register|logout|privacy|payment|twitter|facebook',dest,re.I):
                external[dest]=title
        for tag,href,alt in p.assets:
            dest=unwrap(href,final)
            if dest:assets[dest]={'type':tag,'alt':alt}
        return {'id':id,'status':'retrieved','url':url,'title':p.title[:160],'encoding':enc,'official_links':[{'url':u,'label':t} for u,t in list(links.items())[:180]],'external_candidates':[{'url':u,'label':t} for u,t in list(external.items())[:120]],'asset_count':len(assets),'asset_types':dict(Counter(x['type'] for x in assets.values())),'asset_examples':[{'url':u,**x} for u,x in list(assets.items())[:20]]}
    except Exception as e:return {'id':id,'status':'failed','url':url,'error':str(e)}
def snap(url,date='20101128'):
    s,_,_=fetch('https://archive.org/wayback/available?'+urllib.parse.urlencode({'url':url,'timestamp':date}))
    return json.loads(s).get('archived_snapshots',{}).get('closest',{})

from concurrent.futures import ThreadPoolExecutor
def lookup(t):
    id,url,date=t
    try:
        ss=snap(url,date)
        if ss.get('available'):
            x=inspect(id,ss['url'].replace('http://web.archive.org/','https://web.archive.org/',1))
            x.update(snapshot=ss,original=url,requested_date=date)
        else:x={'id':id,'status':'no-snapshot-reported','original':url,'requested_date':date}
    except Exception as e:x={'id':id,'status':'request-failed','original':url,'error':str(e)}
    return x
targets=[('fan-list-2010','https://pandorasaga.com/community/fansite_list.action','20101128'),('fan-list-2009','http://pandorasaga.com/community/fansite_list.action','20090701'),('fan-list-2013','https://pandorasaga.com/community/fansite_list.action','20130701'),('map','https://pandorasaga.com/support/support6_1.html','20101128'),('home-inner','https://pandorasaga.com/index.action','20101128'),('register-guide','https://pandorasaga.com/community/community1_3.html','20101128'),('intro','https://pandorasaga.com/beginner/beginner1_1.html','20101128'),('start','https://pandorasaga.com/beginner/beginner2_1.html','20101128'),('training','https://pandorasaga.com/beginner/beg_guide01.html','20101128'),('tutorial','https://pandorasaga.com/community/community3_2.html','20101128'),('diary','https://pandorasaga.com/top/diary.html','20101128'),('pjc','http://pandorasaga.com/sp/pj2009/index.html','20090425'),('terms','https://pandorasaga.com/support/support5_2.html','20101128'),('blog','http://ps.ggs.jp/','20080101')]
out=[]
with ThreadPoolExecutor(max_workers=3) as pool:
    for x in pool.map(lookup,targets):
        out.append(x)
        print(json.dumps(x,ensure_ascii=False),flush=True)
# Follow official catalogue pagination only, never submission/login links.
more={}
for x in out:
    if x['id'].startswith('fan-list'):
        for link in x.get('official_links',[]):
            u=link['url'];p=urllib.parse.urlsplit(u)
            if 'fansite_list.action' in p.path and p.query and not re.search(r'login|regist|delete|edit',p.query,re.I):more[u]=link['label']
with ThreadPoolExecutor(max_workers=2) as pool:
    for x in pool.map(lookup,[('fan-page-'+str(i),u,'20101128') for i,u in enumerate(more)][:8]):
        out.append(x);print(json.dumps(x,ensure_ascii=False),flush=True)
# CDX is a metadata inventory, not page content. Bounded query.
try:
    qs=urllib.parse.urlencode([('url','pandorasaga.com/*'),('from','2007'),('to','2020'),('output','json'),('filter','statuscode:200'),('filter','mimetype:text/html'),('collapse','urlkey'),('fl','timestamp,original'),('limit','150')])
    s,_,_=fetch('https://web.archive.org/cdx/search/cdx?'+qs,cap=1000000)
    a=json.loads(s)
    cdx={'id':'cdx','status':'retrieved','count':len(a)-1,'entries':a[1:]}
except Exception as e:cdx={'id':'cdx','status':'failed','error':str(e)}
out.append(cdx);print(json.dumps(cdx,ensure_ascii=False),flush=True)
Path('official-map-report.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
