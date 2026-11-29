"""Inspect only titles, language signals and resource counts from bounded Japanese archive captures."""
import json,re,urllib.request,urllib.parse
from html.parser import HTMLParser
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parents[1]
data=json.loads((ROOT/'data/fan-child-navigation.json').read_text(encoding='utf-8'))
targets=[{'id':s['id'],'url':p['url'],'capture':p['capture']} for s in data['sites'] for p in s['pages'] if p.get('status')=='snapshot-reported']
class Doc(HTMLParser):
 def __init__(self):super().__init__();self.title='';self.intitle=False;self.text=[];self.hidden=0;self.assets=0
 def handle_starttag(self,t,a):
  if t=='title':self.intitle=True
  if t in ('script','style'):self.hidden+=1
  if t in ('img','video','audio','embed','object'):self.assets+=1
 def handle_data(self,d):
  if self.intitle:self.title+=d
  if not self.hidden and d.strip():self.text.append(d)
 def handle_endtag(self,t):
  if t=='title':self.intitle=False
  if t in ('script','style'):self.hidden=max(0,self.hidden-1)
def inspect(x):
 out={'id':x['id'],'url':x['url'],'capture':x['capture']}
 try:
  url=x['capture']['url'].replace('http://web.archive.org/','https://web.archive.org/',1)
  url=re.sub(r'/web/(\d{14})[a-z_]*/',r'/web/\1id_/',url,count=1)
  with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'PandoraSagaResearchArchive/1.0'}),timeout=23) as a:
   if urllib.parse.urlsplit(a.geturl()).hostname!='web.archive.org':raise ValueError('unexpected host')
   raw=a.read(2500001);ct=a.headers.get('Content-Type','')
  if len(raw)>2500000:raise ValueError('oversize')
  if not any(k in raw[:50000].lower() for k in (b'<html',b'<!doctype',b'<head',b'<body',b'<title')):
   return {**out,'status':'non-html-response','prefix_hex':raw[:16].hex(),'content_type':ct,'bytes':len(raw)}
  opts=[]
  m=re.search(br'charset\s*=\s*["\']?([a-zA-Z0-9_-]+)',raw[:16000],re.I)
  for enc in dict.fromkeys([(m.group(1).decode('ascii') if m else None),'utf-8','euc_jp','cp932','shift_jis']):
   if not enc:continue
   try:
    s=raw.decode(enc);count=len(re.findall(r'[\u3040-\u30ff\u3400-\u9fff]',s))
    opts.append((-count,enc,s))
   except (UnicodeError,LookupError):pass
  if not opts:raise ValueError('undecodable')
  _,enc,s=min(opts,key=lambda y:y[0]);d=Doc();d.feed(s)
  jp=sum(len(re.findall(r'[\u3040-\u30ff\u3400-\u9fff]',v)) for v in d.text)
  closed=bool(re.search(r'パスワード認証|Wayback Machine|ログイン|認証が必要',d.title))
  return {**out,'status':'html-retrieved' if jp>=65 and not closed else 'not-game-content-confirmed','title':' '.join(d.title.split())[:130],'japanese_chars':jp,'asset_elements':d.assets,'encoding':enc,'bytes':len(raw)}
 except Exception as e:return {**out,'status':'failed','error':str(e)}
out=[]
with ThreadPoolExecutor(max_workers=4) as pool:
 for x in pool.map(inspect,targets):
  out.append(x);print(json.dumps(x,ensure_ascii=False),flush=True)
(ROOT/'fan-child-replays.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
