"""Dated forum discovery, with small bounded excerpts for editorial review."""
import json,re,time,urllib.parse,urllib.request
from html.parser import HTMLParser
from pathlib import Path
from collections import Counter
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
class Review(HTMLParser):
    def __init__(self):
        super().__init__();self.tags=Counter();self.classes=Counter();self.title='';self.in_title=False;self.anchor=None;self.links=[];self.dt=None;self.dd=None;self.posts=[];self.stack=[];self.block=None;self.blockdepth=0
    def flush(self):
        if self.dd is not None:
            self.posts.append((' '.join((self.dt or '').split()),' '.join(self.dd.split())))
        self.dd=None
    def handle_starttag(self,tag,attrs):
        self.tags[tag]+=1; a=dict(attrs)
        cls=a.get('class') or ''
        for c in cls.split():self.classes[c]+=1
        if tag=='title':self.in_title=True
        if tag=='a':self.anchor=[a.get('href',''),'']
        if tag=='dt':self.flush();self.dt=''
        if tag=='dd':self.flush();self.dd=''
        if self.block is None and (tag=='div' and any(c in cls.split() for c in ['message','post-content','postbody'])):
            self.block='';self.blockdepth=1
        elif self.block is not None and tag=='div':self.blockdepth+=1
    def handle_data(self,d):
        if self.in_title:self.title+=d
        if self.anchor is not None:self.anchor[1]+=d
        if self.dd is not None:self.dd+=d+' '
        elif self.dt is not None:self.dt+=d+' '
        if self.block is not None:self.block+=d+' '
    def handle_endtag(self,tag):
        if tag=='title':self.in_title=False
        if tag=='a' and self.anchor is not None:self.links.append(self.anchor);self.anchor=None
        if tag=='dd':self.flush()
        if self.block is not None and tag=='div':
            self.blockdepth-=1
            if self.blockdepth<=0:self.posts.append(('', ' '.join(self.block.split())));self.block=None
def inspect(id,url):
    try:
        p=Review();p.feed(fetch(url));p.flush()
        threads={}
        for href,title in p.links:
            m=re.search(r'/bbs/read\.cgi/game/40362/(\d{10})(?:/|$)',href)
            title=' '.join(title.split())
            if m and title and not re.search(r'RMT|通販|販売|最安値|^\[-50\]$',title,re.I) and re.search(r'スキル|戦争|職|弓|質問|検証|魔法|パンドラ|騎乗|クラン|装備|狩り|生産',title):
                threads[m.group(1)]={'thread':m.group(1),'title':title,'archive_link':urllib.parse.urljoin('https://web.archive.org/',href)}
        return {'id':id,'status':'retrieved','title':p.title[:150],'threads':list(threads.values())[:40],'post_count':len(p.posts),'tags':{k:p.tags[k] for k in ['dt','dd','div','a']},'common_classes':p.classes.most_common(12),'term_counts':{term:sum(term in t for _,t in p.posts) for term in ['熟練','攻撃力','防御力','詠唱','ディレイ','耐性','鍛錬','ステ振り','回避','命中','スキル']}}
    except Exception as e:return {'id':id,'status':'failed','error':str(e)}
out=[]
for id,original,date in [('062-early','http://jbbs.livedoor.jp/game/40362/','20081001'),('200','http://jbbs.livedoor.jp/bbs/read.cgi/game/40362/1198347213/','20090101'),('199','http://yuzuru.2ch.net/test/read.cgi/mmoqa/1289993769/','20110101')]:
    try:
        snap=json.loads(fetch('https://archive.org/wayback/available?'+urllib.parse.urlencode({'url':original,'timestamp':date}))).get('archived_snapshots',{}).get('closest',{})
        item={'id':id,'original':original,'requested_date':date,'snapshot':snap}
        if snap.get('available'):
            item.update(inspect(id,snap['url'].replace('http://web.archive.org/','https://web.archive.org/',1)))
        else:item['status']='no-snapshot-reported'
    except Exception as e:item={'id':id,'status':'request-failed','error':str(e)}
    out.append(item);print(json.dumps(item,ensure_ascii=False),flush=True);time.sleep(1)
for id,url in [('063','https://web.archive.org/web/20111008120406/http://yuzuru.2ch.net:80/test/read.cgi/mmoqa/1303439478/'),('194','https://web.archive.org/web/20140818184744/http://www2.atpaint.jp/pandora/index.htm'),('195','https://web.archive.org/web/20130718180503/http://null.mys-web.net:80/pandora/old/'),('197','https://web.archive.org/web/20090216235333/http://pandorasaga.hp.infoseek.co.jp:80/Simulator.html')]:
    item=inspect(id,url);out.append(item);print(json.dumps(item,ensure_ascii=False),flush=True);time.sleep(1)
Path('dated-forum-report.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
