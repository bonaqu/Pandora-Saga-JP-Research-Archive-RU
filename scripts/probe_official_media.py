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



import hashlib
from concurrent.futures import ThreadPoolExecutor
data=json.loads((ROOT/'data/official-media.json').read_text(encoding='utf-8'))
def probe(a):
    url=a['url'];result={'url':url}
    try:
        ss=snap(url,'20101128');result['snapshot']=ss
        if not ss.get('available'):return {**result,'status':'no-snapshot-reported'}
        ts=ss.get('timestamp','')
        if not ('2007'<=ts[:4]<='2020'):return {**result,'status':'outside-period'}
        replay=ss['url'].replace('http://web.archive.org/','https://web.archive.org/',1)
        replay=re.sub(r'/web/(\d{4,14})[a-z_]*/',r'/web/\1id_/',replay,count=1)
        req=urllib.request.Request(replay,headers={'User-Agent':'PandoraSagaResearchArchive/1.0','Range':'bytes=0-63'})
        with urllib.request.urlopen(req,timeout=22) as res:
            if urllib.parse.urlsplit(res.geturl()).hostname!='web.archive.org':raise ValueError('unexpected host')
            raw=res.read(64);ct=res.headers.get('Content-Type','');size=res.headers.get('Content-Length')
        kind='jpeg' if raw.startswith(b'\xff\xd8\xff') else 'png' if raw.startswith(b'\x89PNG\r\n\x1a\n') else 'gif' if raw.startswith((b'GIF87a',b'GIF89a')) else 'zip' if raw.startswith(b'PK\x03\x04') else 'swf' if raw.startswith((b'FWS',b'CWS',b'ZWS')) else 'other'
        return {**result,'status':'signature-confirmed' if kind!='other' else 'unconfirmed-response','kind':kind,'content_type':ct,'response_length':size}
    except Exception as e:return {**result,'status':'request-failed','error':str(e)}
groups=[
[a for a in data['assets'] if a['url'].endswith('.zip')],
[a for a in data['assets'] if '/concept/' in a['url'] and re.search(r'art_chara_\d+\.jpg$',a['url'])],
[a for a in data['assets'] if '/screen_shot_img/' in a['url']][:6],
[a for a in data['assets'] if '/skill_img/' in a['url']][:8],
[a for a in data['assets'] if a['url'].endswith('.swf')][:2]]
targets=[a for g in groups for a in g]
out=[]
with ThreadPoolExecutor(max_workers=3) as pool:
    for x in pool.map(probe,targets):
        out.append(x);print(json.dumps(x,ensure_ascii=False),flush=True)
Path('media-probe-report.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
