"""Get the two related Japanese Wikipedia articles at fixed, openly licensed revisions."""
import json,urllib.parse,urllib.request,hashlib
targets={111778967:'ウィローエンターテイメント',110292744:'ロッソインデックス'}
for rev,title in targets.items():
    params=urllib.parse.urlencode({'action':'query','prop':'revisions','revids':rev,'rvprop':'ids|timestamp|content','rvslots':'main','format':'json','formatversion':'2'})
    url='https://ja.wikipedia.org/w/api.php?'+params
    req=urllib.request.Request(url,headers={'User-Agent':'PandoraSagaJPArchiveRU/1.0 (https://github.com/bonaqu/Pandora-Saga-JP-Research-Archive-RU; editorial archive)'})
    with urllib.request.urlopen(req,timeout=40) as response:
        payload=json.load(response)
    page=payload['query']['pages'][0];revision=page['revisions'][0]
    assert page['title']==title and revision['revid']==rev
    content=revision['slots']['main']['content']
    assert len(content)>800
    print(json.dumps({'title':title,'revision':rev,'timestamp':revision['timestamp'],'sha256':hashlib.sha256(content.encode()).hexdigest()},ensure_ascii=False),flush=True)
    print('BEGIN CC BY-SA SOURCE',rev,flush=True)
    print(content,flush=True)
    print('END SOURCE',rev,flush=True)
