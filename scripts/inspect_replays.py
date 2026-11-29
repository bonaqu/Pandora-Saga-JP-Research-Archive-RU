"""Check dated archive metadata and a few replay pages; do not republish page bodies."""
import json, time, urllib.parse, urllib.request, re
from html.parser import HTMLParser
from pathlib import Path
root=Path(__file__).resolve().parents[1]
e=json.loads((root/'data/archive-evidence.json').read_text(encoding='utf-8'))
out=[]
def get(url,limit=2500000):
    req=urllib.request.Request(url,headers={'User-Agent':'PandoraSagaResearchArchive/1.0'})
    with urllib.request.urlopen(req,timeout=18) as res:
        if urllib.parse.urlsplit(res.geturl()).hostname not in ('archive.org','web.archive.org'):
            raise ValueError('unexpected redirect host')
        return res.read(limit+1),res.geturl(),res.headers.get_content_charset(),res.status
class Inspect(HTMLParser):
    def __init__(self):
        super().__init__(); self.title='';self.in_title=False;self.links=[];self.chars=0;self.ignored=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'): self.ignored+=1
        if tag=='title': self.in_title=True
        if tag=='a':
            href=dict(attrs).get('href','')
            if href and len(href)<500 and re.search(r'(?:read\.cgi|bbs\.cgi|information_detail|fansite|blog-entry)',href,re.I): self.links.append(href)
    def handle_endtag(self,tag):
        if tag=='title': self.in_title=False
        if tag in ('script','style'): self.ignored=max(0,self.ignored-1)
    def handle_data(self,data):
        if self.in_title: self.title+=data
        if not self.ignored: self.chars+=len(data.strip())
def probe(item):
    try:
        raw,final,charset,http=get(item['url'])
        if len(raw)>2500000: raise ValueError('body exceeds size limit')
        encodings=[charset] if charset else []
        encodings+=['utf-8','cp932','euc_jp']
        decoded=None
        for enc in encodings:
            try: decoded=raw.decode(enc);break
            except (UnicodeError,LookupError): pass
        if decoded is None: decoded=raw.decode('utf-8',errors='replace')
        p=Inspect();p.feed(decoded)
        item.update(status='replay-retrieved',http=http,final=final,title=p.title[:180],bytes=len(raw),text_chars=p.chars,candidate_links=list(dict.fromkeys(p.links))[:35])
    except Exception as ex: item.update(status='replay-failed',error=str(ex))
    out.append(item);print(json.dumps(item,ensure_ascii=False),flush=True);time.sleep(1)
for x in e['results']:
    if x['id'] in ('062','063','065','066','067','069'):
        probe({'id':x['id'],'url':x['snapshot']['url'].replace('http://web.archive.org/','https://web.archive.org/',1)})
for id,url,date in [('068','http://pandorasaga.com/','20101130'),('188','https://pandorasaga.com/top/information_detail.action?id=3577','20101130'),('188-http','http://pandorasaga.com/top/information_detail.action?id=3577','20101130'),('064','http://toki.2ch.net/test/read.cgi/mmo/1310296347/','20110715')]:
    item={'id':id,'original':url,'requested_date':date}
    try:
        raw,_,_,_=get('https://archive.org/wayback/available?'+urllib.parse.urlencode({'url':url,'timestamp':date}))
        snap=json.loads(raw).get('archived_snapshots',{}).get('closest',{})
        item.update(status='snapshot-reported' if snap.get('available') else 'no-snapshot-reported',snapshot=snap)
    except Exception as ex: item.update(status='request-failed',error=str(ex))
    out.append(item);print(json.dumps(item,ensure_ascii=False),flush=True);time.sleep(1)
Path('replay-report.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
