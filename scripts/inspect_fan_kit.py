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




import io,zipfile,hashlib
from collections import Counter
kit_url='https://web.archive.org/web/20101128040431id_/http://pandorasaga.com/img/community/pandora_fansitekit.zip'
def inspect_kit():
    try:
        req=urllib.request.Request(kit_url,headers={'User-Agent':'PandoraSagaResearchArchive/1.0'})
        with urllib.request.urlopen(req,timeout=35) as res:
            if urllib.parse.urlsplit(res.geturl()).hostname!='web.archive.org':raise ValueError('unexpected host')
            raw=res.read(16*1024*1024+1)
        if len(raw)>16*1024*1024:raise ValueError('archive exceeds limit')
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist()
            if len(infos)>500 or sum(x.file_size for x in infos)>50*1024*1024:raise ValueError('ZIP exceeds safety limit')
            if any(x.flag_bits&1 for x in infos):raise ValueError('encrypted entries')
            if any(x.file_size>8*1024*1024 or x.file_size/max(x.compress_size,1)>300 for x in infos):raise ValueError('entry exceeds safety limit')
            bad=z.testzip()
            types=dict(Counter(Path(x.filename).suffix.lower() or '[none]' for x in infos if not x.is_dir()))
            docs=[{'name':x.filename,'size':x.file_size} for x in infos if re.search(r'readme|license|著作権|利用規約|copyright',x.filename,re.I)]
            return {'id':'kit','status':'integrity-confirmed' if bad is None else 'crc-failed','bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'entries':len(infos),'types':types,'documentation_candidates':docs}
    except Exception as e:return {'id':'kit','status':'failed','error':str(e)}
# Inspect only markers of usage clauses, not the complete historical text.
class Terms(HTMLParser):
    def __init__(self):super().__init__();self.hidden=0;self.chunks=[]
    def handle_starttag(self,t,a):
        if t in ('style','script'):self.hidden+=1
    def handle_endtag(self,t):
        if t in ('style','script'):self.hidden=max(0,self.hidden-1)
    def handle_data(self,d):
        if not self.hidden and d.strip():self.chunks.append(d.strip())
def inspect_terms(id,url):
    try:
        s,_,enc=fetch(url);p=Terms();p.feed(s)
        terms=['著作権','転載','再配布','商用','非営利','加工','改変','翻訳','許可','禁止','スクリーンショット','ファンサイトキット']
        counts={t:sum(t in x for x in p.chunks) for t in terms}
        return {'id':id,'status':'retrieved','encoding':enc,'clause_markers':counts}
    except Exception as e:return {'id':id,'status':'failed','error':str(e)}
out=[inspect_kit(),inspect_terms('guidelines','https://web.archive.org/web/20101127185038/https://pandorasaga.com/community/community1_2.html'),inspect_terms('fan-kit-page','https://web.archive.org/web/20101127232252/https://pandorasaga.com/community/community1_6.html')]
for x in out:print(json.dumps(x,ensure_ascii=False),flush=True)
Path('kit-integrity-report.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
