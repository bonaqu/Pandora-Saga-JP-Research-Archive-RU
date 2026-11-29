"""Discover bounded public child-page metadata from known Japanese fan captures."""
import json,re,urllib.request,urllib.parse
from html.parser import HTMLParser
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parents[1]
def fetch(url,cap=3000000):
    req=urllib.request.Request(url,headers={'User-Agent':'PandoraSagaResearchArchive/1.0'})
    with urllib.request.urlopen(req,timeout=22) as r:
        if urllib.parse.urlsplit(r.geturl()).hostname!='web.archive.org':raise ValueError('unexpected host')
        raw=r.read(cap+1); charset=r.headers.get_content_charset(); final=r.geturl()
    if len(raw)>cap:raise ValueError('response too large')
    m=re.search(br'charset\s*=\s*["\']?([a-zA-Z0-9_-]+)',raw[:20000],re.I)
    declared=m.group(1).decode('ascii') if m else None
    opts=[]
    for enc in dict.fromkeys([declared,charset,'utf-8','cp932','euc_jp','shift_jis']):
        if not enc:continue
        try:
            s=raw.decode(enc)
            jp=len(re.findall(r'[\u3040-\u30ff\u3400-\u9fff]',s))
            bad=s.count('\ufffd')*100+sum(s.count(x) for x in ('Ã','Â','縺','譁','�'))*3
            opts.append((bad,-jp,enc,s))
        except (UnicodeError,LookupError):pass
    if not opts:raise ValueError('encoding unconfirmed')
    _,_,enc,s=min(opts,key=lambda x:x[:2]);return s,final,enc
class Scan(HTMLParser):
    def __init__(self):super().__init__();self.title='';self.intitle=False;self.active=None;self.links=[];self.assets=0;self.jp_chars=0;self.hidden=0
    def handle_starttag(self,t,attrs):
        a=dict(attrs)
        if t in ('style','script'):self.hidden+=1
        if t=='title':self.intitle=True
        if t=='a':
            if self.active:self.links.append(self.active)
            self.active=[a.get('href',''),'']
        if t in ('img','object','video','embed','audio'):self.assets+=1
        if t=='img' and self.active:self.active[1]+=a.get('alt','')
    def handle_data(self,d):
        if self.intitle:self.title+=d
        if self.active:self.active[1]+=d
        if not self.hidden:self.jp_chars+=len(re.findall(r'[\u3040-\u30ff\u3400-\u9fff]',d))
    def handle_endtag(self,t):
        if t in ('style','script'):self.hidden=max(0,self.hidden-1)
        if t=='title':self.intitle=False
        if t=='a' and self.active:self.links.append(self.active);self.active=None
def raw_capture(url):
    return re.sub(r'/web/(\d{14})[a-z_]*/',r'/web/\1id_/',url.replace('http://web.archive.org/','https://web.archive.org/',1),count=1)
def original_link(href,base):
    if not href or href.startswith('#'):return ''
    m=re.match(r'(?:https?://web\.archive\.org)?/web/\d{4,14}[a-z_]*/(https?://.+)',href)
    if m:href=m.group(1)
    u=urllib.parse.urlsplit(urllib.parse.urljoin(base,href))
    if u.scheme not in ('http','https') or not u.hostname or u.hostname in ('archive.org','web.archive.org'):return ''
    if u.username or u.password:return ''
    return urllib.parse.urlunsplit((u.scheme,u.netloc,u.path,u.query,''))
def scope(url):
    u=urllib.parse.urlsplit(url);h=u.hostname or ''
    parts=[x for x in u.path.split('/') if x]
    if h in ('ameblo.jp','blog.goo.ne.jp','1st.geocities.jp','www12.ocn.ne.jp','wiki.livedoor.jp','www16.atpages.jp','daijiten.dip.jp') and parts:return h,'/'+parts[0]
    return h,''
def belongs(url,root):
    h,p=scope(root);u=urllib.parse.urlsplit(url)
    return u.hostname==h and (not p or u.path==p or u.path.startswith(p+'/'))
def canonical(url):
    u=urllib.parse.urlsplit(url);return (u.hostname or '',u.path.rstrip('/'),u.query)
def inspect_fan(f):
    root=f['url'];id=f['id'];snap=f['probe']['snapshot'];capture=snap['url'];ts=snap['timestamp']
    try:
        s,final,enc=fetch(raw_capture(capture));p=Scan();p.feed(s)
        if p.jp_chars<30 or re.search(r'パスワード認証|Wayback Machine|password|ログイン',p.title,re.I):return {'id':id,'status':'not-confirmed-content','title':p.title[:120],'jp_chars':p.jp_chars}
        same={};out={}
        for href,label in p.links:
            dest=original_link(href,root);label=' '.join(label.split())[:90]
            if not dest or canonical(dest)==canonical(root) or not label or re.search(r'login|register|logout|privacy|payment|amazon|amazonaws|rmt|trackback|admin|edit|delete|javascript|javascript:|mail|captcha|rss|comment|search',dest,re.I):continue
            u=urllib.parse.urlsplit(dest)
            if re.search(r'\.(?:jpg|jpeg|png|gif|zip|exe|swf|mp4|js|css)$',u.path,re.I):continue
            if belongs(dest,root):
                same.setdefault(canonical(dest),{'url':dest,'label':label})
            elif re.search(r'パンドラ|pandora|クラン|pansaga',label+' '+dest,re.I):
                out.setdefault(canonical(dest),{'url':dest,'label':label})
        return {'id':id,'status':'retrieved','title':' '.join(p.title.split())[:150],'encoding':enc,'snapshot':snap,'jp_chars':p.jp_chars,'asset_elements':p.assets,'internal_count':len(same),'external_count':len(out),'internal':list(same.values())[:36],'external':list(out.values())[:12]}
    except Exception as e:return {'id':id,'status':'failed','error':str(e)}
data=json.loads((ROOT/'data/registered-fansites.json').read_text(encoding='utf-8'))
targets=[f for f in data['sites'] if f.get('probe',{}).get('status')=='retrieved' and f.get('probe',{}).get('snapshot',{}).get('timestamp','')[:4]<='2019' and not re.search(r'パスワード認証|Wayback Machine',f.get('probe',{}).get('title') or '')]
out=[]
with ThreadPoolExecutor(max_workers=4) as pool:
    for x in pool.map(inspect_fan,targets):
        out.append(x);print(json.dumps(x,ensure_ascii=False),flush=True)
Path('fan-navigation-report.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
