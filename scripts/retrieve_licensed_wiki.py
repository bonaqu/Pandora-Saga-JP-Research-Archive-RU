"""Retrieve the openly licensed Japanese article at a pinned revision for editorial translation."""
import json,urllib.parse,urllib.request,hashlib
rev=110690313
params=urllib.parse.urlencode({'action':'query','prop':'revisions','revids':rev,'rvprop':'ids|timestamp|content','rvslots':'main','format':'json','formatversion':'2'})
url='https://ja.wikipedia.org/w/api.php?'+params
req=urllib.request.Request(url,headers={'User-Agent':'PandoraSagaJPArchiveRU/1.0 (https://github.com/bonaqu/Pandora-Saga-JP-Research-Archive-RU; editorial archive)'})
with urllib.request.urlopen(req,timeout=40) as response:
    payload=json.load(response)
page=payload['query']['pages'][0]
assert page['title']=='パンドラサーガ'
revision=page['revisions'][0]
assert revision['revid']==rev
content=revision['slots']['main']['content']
assert len(content)>1000
print(json.dumps({'title':page['title'],'revision':rev,'timestamp':revision['timestamp'],'sha256':hashlib.sha256(content.encode()).hexdigest()},ensure_ascii=False))
print('BEGIN CC BY-SA 4.0 SOURCE; authors https://ja.wikipedia.org/w/index.php?title=パンドラサーガ&action=history')
print(content)
print('END SOURCE')
