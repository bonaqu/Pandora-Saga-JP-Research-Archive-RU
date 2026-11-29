"""Identify forum topic titles and dates; record metadata, not copies of posts."""
import csv,json,re,time,urllib.parse,urllib.request
from html.parser import HTMLParser
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def fetch(url,cap=3000000):
    req=urllib.request.Request(url,headers={'User-Agent':'PandoraSagaResearchArchive/1.0'})
    with urllib.request.urlopen(req,timeout=18) as res:
        if urllib.parse.urlsplit(res.geturl()).hostname not in ('archive.org','web.archive.org'): raise ValueError('unexpected host')
        raw=res.read(cap+1);charset=res.headers.get_content_charset()
    if len(raw)>cap: raise ValueError('size limit')
    for enc in [charset,'utf-8','cp932','euc_jp']:
        if not enc:continue
        try:return raw.decode(enc)
        except (UnicodeError,LookupError):pass
    return raw.decode('utf-8',errors='replace')
class Index(HTMLParser):
    def __init__(self):super().__init__();self.a=None;self.links=[];self.in_dd=False;self.post='';self.posts=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a': self.a=[dict(attrs).get('href',''),'']
        if tag=='dd': self.in_dd=True;self.post=''
    def handle_data(self,d):
        if self.a is not None:self.a[1]+=d
        if self.in_dd:self.post+=d+' '
    def handle_endtag(self,tag):
        if tag=='a' and self.a is not None:
            self.links.append(self.a);self.a=None
        if tag=='dd' and self.in_dd:
            self.posts.append(self.post.strip());self.in_dd=False
def index(id,url):
    try:
        p=Index();p.feed(fetch(url));topics={}
        for href,title in p.links:
            m=re.search(r'/bbs/read\.cgi/game/40362/(\d{10})(?:/|$)',href)
            title=' '.join(title.split())
            if m and title and len(title)<=150 and not re.fullmatch(r'\d+',title):
                topics[m.group(1)]={'thread':m.group(1),'title':title,'archive_link':urllib.parse.urljoin('https://web.archive.org/',href)}
        return {'id':id,'status':'retrieved','threads':list(topics.values())[:150],'post_count':len(p.posts),'term_counts':{term:sum(term in t for t in p.posts) for term in ['熟練','攻撃力','防御力','詠唱','ディレイ','耐性','鍛錬','ステ振り','回避','命中','スキル']}}
    except Exception as ex:return {'id':id,'status':'failed','error':str(ex)}
out=[]
for id,url in [('062','https://web.archive.org/web/20130216010629/http://jbbs.livedoor.jp/game/40362/'),('063','https://web.archive.org/web/20111008120406/http://yuzuru.2ch.net:80/test/read.cgi/mmoqa/1303439478/'),('188','https://web.archive.org/web/20101128023209/https://pandorasaga.com/top/information_detail.action?id=3577')]:
    x=index(id,url);out.append(x);print(json.dumps(x,ensure_ascii=False),flush=True);time.sleep(1)
with (root/'data/sources-extra.csv').open(encoding='utf-8-sig',newline='') as f:
    targets=[r for r in csv.DictReader(f) if r['id'] in [str(i) for i in range(191,199)]]
for r in targets:
    item={'id':r['id'],'original':r['url']}
    try:
        data=json.loads(fetch('https://archive.org/wayback/available?'+urllib.parse.urlencode({'url':r['url']})))
        snap=data.get('archived_snapshots',{}).get('closest',{})
        item.update(status='snapshot-reported' if snap.get('available') else 'no-snapshot-reported',snapshot=snap)
    except Exception as e:item.update(status='request-failed',error=str(e))
    out.append(item);print(json.dumps(item,ensure_ascii=False),flush=True);time.sleep(1)
Path('forum-index-report.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
