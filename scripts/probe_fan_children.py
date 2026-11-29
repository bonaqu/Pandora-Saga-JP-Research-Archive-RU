"""Bounded Wayback availability probe for subpages linked from historic fan sites."""
import json,re,urllib.parse,urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
data=json.loads((ROOT/'data/fan-child-navigation.json').read_text(encoding='utf-8'))
# Choose sites whose root has verified Japanese gameplay content and many child pages.
targets=[]
for item in sorted(data['sites'],key=lambda x:-len(x['pages'])):
 if item['id'] not in ('268','230','237','239','245','246','248','251','253','258','262','266'):continue
 for p in item['pages'][:12]:targets.append({'id':item['id'],'url':p['url'],'rootSnapshot':item['rootSnapshot']})
targets=targets[:90]
def probe(item):
 result={'id':item['id'],'url':item['url']}
 try:
  root_date=re.search(r'/web/(\d{8})',item['rootSnapshot'] or '')
  date=root_date.group(1) if root_date else '20101128'
  req=urllib.request.Request('https://archive.org/wayback/available?'+urllib.parse.urlencode({'url':item['url'],'timestamp':date}),headers={'User-Agent':'PandoraSagaResearchArchive/1.0'})
  with urllib.request.urlopen(req,timeout=18) as h: data=json.loads(h.read(120000))
  snap=data.get('archived_snapshots',{}).get('closest',{})
  if snap.get('available') and re.match(r'^https?://web.archive.org/web/\d{8,14}/https?://',snap.get('url','')):
   return {**result,'status':'snapshot-reported','snapshot':snap}
  return {**result,'status':'no-snapshot-reported'}
 except Exception as e:return {**result,'status':'failed','error':str(e)}
out=[]
with ThreadPoolExecutor(max_workers=4) as pool:
 for x in pool.map(probe,targets):
  out.append(x);print(json.dumps(x,ensure_ascii=False),flush=True)
(ROOT/'fan-child-probe-report.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
