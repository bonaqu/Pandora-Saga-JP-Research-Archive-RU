"""Extract only link and asset metadata from the historical official site; never publish raw HTML."""
import json,re,time,urllib.request,urllib.parse
from html.parser import HTMLParser
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
def fetch(url,cap=3000000):
    req=urllib.request.Request(url,headers={'User-Agent':'PandoraSagaResearchArchive/1.0'})
    with archive_opener.open(req,timeout=22) as r:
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






import hashlib
class ArchiveOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if urllib.parse.urlsplit(newurl).hostname not in ('web.archive.org','archive.org'):
            raise ValueError('redirect outside archive')
        return super().redirect_request(req,fp,code,msg,headers,newurl)
archive_opener=urllib.request.build_opener(ArchiveOnlyRedirect())
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, urljoin, unquote
NOTICE='https://web.archive.org/web/20130507123015/http://pandorasaga.com/top/information_detail.action?id=6729'
CAMPAIGN='https://web.archive.org/web/20101128023209/https://pandorasaga.com/top/information_detail.action?id=3577'
def load_page(url):
    html,final,encoding=fetch(url);p=Scan();p.feed(html)
    assets={}
    for tag,href,alt in p.assets:
        dest=unwrap(href,final)
        if dest:assets.setdefault(dest,{'url':dest,'kind':tag})
    links={}
    for href,label in p.links:
        dest=unwrap(href,final)
        if dest:links[dest]=' '.join(label.split())[:100]
    return p,assets,links,encoding,final
def asset_probe_once(a,replay):
    url=a['url'];kind=a['kind']
    result=dict(a)
    if urlsplit(url).hostname not in ('pandorasaga.com','www.pandorasaga.com'):
        return dict(result,status='external-not-fetched')
    try:
        req=urllib.request.Request(replay,headers={'User-Agent':'PandoraSagaResearchArchive/1.0'})
        with archive_opener.open(req,timeout=10) as res:
            final=res.geturl();typ=res.headers.get_content_type();raw=res.read(8000001)
            if urlsplit(final).hostname!='web.archive.org':raise ValueError('outside archive')
        stamp=re.search(r'/web/(\d{14})',final)
        if not stamp or not '2007'<=stamp[1][:4]<='2020':raise ValueError('outside historical range')
        if len(raw)>8000000:return dict(result,status='size-limit',replay=final)
        if raw.startswith(b'\x89PNG\r\n\x1a\n'):sig='png'
        elif raw.startswith(b'\xff\xd8\xff'):sig='jpeg'
        elif raw.startswith((b'GIF87a',b'GIF89a')):sig='gif'
        elif raw.startswith((b'FWS',b'CWS',b'ZWS')):sig='swf'
        elif raw.startswith(b'\x00\x00\x01\x00'):sig='ico'
        elif raw.startswith(b'RIFF') and raw[8:12]==b'WEBP':sig='webp'
        elif typ=='text/css' and b'<html' not in raw[:1024].lower() and (b'{' in raw and b'}' in raw or b'@import' in raw):sig='css'
        elif typ in ('application/javascript','text/javascript','application/x-javascript') and b'<html' not in raw[:1024].lower():sig='js'
        else:sig='unverified'
        return dict(result,status='signature-confirmed' if sig!='unverified' else 'unexpected-content',replay=final,timestamp=stamp[1],mime=typ,format=sig,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    except Exception as e:return dict(result,status='unresolved',error=str(e))
def asset_probe(a):
    url=a['url'];host=urlsplit(url).hostname
    if host not in ('pandorasaga.com','www.pandorasaga.com'):
        reason='archive-toolbar' if host and (host=='web-static.archive.org' or host.endswith('.archive.org')) else 'third-party-tracking-or-service'
        return dict(a,status='external-not-fetched',reason=reason)
    if urlsplit(url).path=='/getloginimage':return dict(a,status='dynamic-login-not-fetched')
    attempts=[]
    for source in dict.fromkeys([url,url.replace('http://','https://',1)]):
        replay='https://web.archive.org/web/20130507123015id_/'+source
        x=asset_probe_once(a,replay)
        attempts.append({'requested':replay,'status':x['status'],'error':x.get('error')})
        if x['status']=='signature-confirmed':return dict(x,attempts=attempts)
    try:
        # Metadata lookup, then replay an exact historical capture if reported.
        ss=snap(url,'20130507')
        if ss.get('available') and '2007'<=ss['timestamp'][:4]<='2020':
            exact='https://web.archive.org/web/'+ss['timestamp']+'id_/'+url
            if exact not in {x['requested'] for x in attempts}:
                x=asset_probe_once(a,exact);attempts.append({'requested':exact,'status':x['status'],'error':x.get('error')})
                if x['status']=='signature-confirmed':return dict(x,attempts=attempts)
    except Exception as e:attempts.append({'requested':'availability','status':'request-failed','error':str(e)})
    return dict(x,attempts=attempts)
def campaign():
    try:
        p,assets,links,enc,final=load_page(CAMPAIGN)
        internal=[{'url':u,'label':l} for u,l in links.items() if urlsplit(u).hostname in ('pandorasaga.com','www.pandorasaga.com') and 'fansite_list.action' in u]
        candidates=[{'url':u,'label':l} for u,l in links.items() if urlsplit(u).hostname not in ('pandorasaga.com','www.pandorasaga.com','archive.org','web.archive.org') and not re.search(r'login|regist|twitter|facebook|payment|privacy|adobe|macromedia',u,re.I)]
        return {'status':'retrieved','snapshot':final,'encoding':enc,'catalogueLinks':internal,'externalCandidates':candidates}
    except Exception as e:return {'status':'unresolved','error':str(e)}
def fan_lookup(x):
    try:
        s=snap(x['url'],'20101128')
        return dict(x,snapshot=s,status='snapshot-reported' if s.get('available') and '2007'<=s['timestamp'][:4]<='2020' else 'no-historical-snapshot-reported')
    except Exception as e:return dict(x,status='request-failed',error=str(e))
report={'notice':{'status':'unresolved'},'campaign':campaign()}
try:
    p,assets,links,enc,final=load_page(NOTICE)
    report['notice']={'status':'retrieved','snapshot':final,'encoding':enc,'resourceCount':len(assets),'assets':[]}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for x in pool.map(asset_probe,assets.values()):
            report['notice']['assets'].append(x);print('ASSET '+json.dumps(x,ensure_ascii=False),flush=True)
except Exception as e:report['notice']={'status':'unresolved','error':str(e)}
with ThreadPoolExecutor(max_workers=3) as pool:
    report['campaign']['candidateProbes']=list(pool.map(fan_lookup,[x for x in report['campaign'].get('externalCandidates',[]) if urlsplit(x['url']).hostname not in ('help.archive.org','www.rossoindex.com','www.goldsky.com.tw')][:30]))
print('CAMPAIGN '+json.dumps(report['campaign'],ensure_ascii=False),flush=True)
print('NOTICE '+json.dumps({k:v for k,v in report['notice'].items() if k!='assets'},ensure_ascii=False),flush=True)
Path('portal-resource-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
