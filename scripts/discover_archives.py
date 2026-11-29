"""Bounded Wayback availability check; no pages downloaded or republished."""
import csv, json, time, urllib.parse, urllib.request
from pathlib import Path
root=Path(__file__).resolve().parents[1]
with (root/'data/sources.csv').open(encoding='utf-8-sig',newline='') as f:
    targets=[r for r in csv.DictReader(f) if r['status']=='archive']
results=[]
for r in targets[:18]:
    url='https://archive.org/wayback/available?'+urllib.parse.urlencode({'url':r['url']})
    item={'id':r['id'],'original':r['url']}
    try:
        req=urllib.request.Request(url,headers={'User-Agent':'PandoraSagaResearchArchive/1.0'})
        with urllib.request.urlopen(req,timeout=12) as res:
            data=json.load(res)
        closest=data.get('archived_snapshots',{}).get('closest',{})
        item.update(status='snapshot-reported' if closest.get('available') else 'no-snapshot-reported',snapshot=closest)
    except Exception as e:
        item.update(status='request-failed',error=str(e))
    results.append(item)
    print(json.dumps(item,ensure_ascii=False),flush=True)
    time.sleep(1)
Path('archive-probe.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
