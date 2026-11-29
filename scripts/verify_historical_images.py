"""Read bounded historical images in memory; report integrity, dimensions and hashes only."""
import json,re,io,hashlib,urllib.request,urllib.parse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
Image.MAX_IMAGE_PIXELS=25000000
data=json.loads((ROOT/'data/official-media.json').read_text(encoding='utf-8'))
def request(url,limit):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'PandoraSagaResearchArchive/1.0'}),timeout=22) as r:
        if urllib.parse.urlsplit(r.geturl()).hostname not in ('web.archive.org','archive.org'):raise ValueError('unexpected host')
        raw=r.read(limit+1)
    if len(raw)>limit:raise ValueError('size limit')
    return raw
def probe(a):
    url=a['url'];ret={'url':url}
    try:
        snap=a.get('probe',{}).get('snapshot',{})
        if not snap.get('available'):
            raw=request('https://archive.org/wayback/available?'+urllib.parse.urlencode({'url':url,'timestamp':'20101128'}),200000)
            snap=json.loads(raw).get('archived_snapshots',{}).get('closest',{})
        if not snap.get('available'):return {**ret,'status':'no-snapshot-reported'}
        ret['snapshot']=snap
        if not ('2007'<=snap['timestamp'][:4]<='2020'):return {**ret,'status':'outside-period'}
        replay=re.sub(r'/web/(\d{14})[a-z_]*/',r'/web/\1id_/',snap['url'].replace('http://web.archive.org/','https://web.archive.org/',1),count=1)
        raw=request(replay,10*1024*1024)
        with Image.open(io.BytesIO(raw)) as im:
            kind=im.format;size=im.size
            if kind not in ('JPEG','GIF','PNG'):raise ValueError('unexpected format')
            if size[0]*size[1]>25000000:raise ValueError('pixel limit')
            im.verify()
        with Image.open(io.BytesIO(raw)) as im:im.load()
        return {**ret,'status':'integrity-confirmed','kind':kind.lower(),'width':size[0],'height':size[1],'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
    except Exception as e:return {**ret,'status':'failed','error':str(e)}
candidates=[a for a in data['assets'] if a.get('probe',{}).get('status')=='signature-confirmed' and a.get('probe',{}).get('kind') in ('jpeg','png','gif')]
more=[a for a in data['assets'] if not a.get('probe') and re.search(r'/(?:concept|screen_shot_img|skill_img)/.*\.(?:jpg|jpeg|png|gif)$',a['url'],re.I)]
targets=candidates+more[:24]
out=[]
with ThreadPoolExecutor(max_workers=3) as pool:
    for x in pool.map(probe,targets):
        out.append(x);print(json.dumps(x,ensure_ascii=False),flush=True)
Path('image-integrity-report.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
