from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit, unquote
import json
root=Path('dist').resolve()
class Links(HTMLParser):
    def __init__(self): super().__init__(); self.links=[]
    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if k in ('href','src') and v: self.links.append(v)
for p in root.rglob('*.html'):
    parser=Links(); parser.feed(p.read_text(encoding='utf-8'))
    for link in parser.links:
        u=urlsplit(link)
        if u.scheme or not u.path: continue
        target=(p.parent/unquote(u.path)).resolve()
        assert target.is_relative_to(root) and target.is_file(),(p,link)
rows=json.loads((root/'sources.json').read_text())
assert len(rows)+1==len(list((root/'pages').glob('*.html')))
assert (root/'pages/172.html').is_file() and (root/'pages/165.html').is_file()
terms=json.loads((root/'terminology-crosswalk.json').read_text(encoding='utf-8'))['rows']
assert len(terms)>=280 and len({x['id'] for x in terms})==len(terms)
assert next(x for x in terms if x['id']=='skill_entry.7.9')['ru']=='Пятикратный выстрел'
assert next(x for x in terms if x['id']=='job.9')['ru']=='Стрелок'
print('Terminology crosswalk checked:',len(terms))
assert len({r['id'] for r in rows})==len(rows)
print('All internal links and source IDs checked:',len(rows))

reader=json.loads((root/'reader-extension'/'terms.json').read_text(encoding='utf-8'))
assert reader['マルチショット']=='Пятикратный выстрел' and reader['スナイパー']=='Стрелок'
assert (root/'reader-extension.zip').is_file() and (root/'reader.html').is_file()
print('Reader terminology checked:',len(reader))

media=json.loads((root/'official-media.json').read_text(encoding='utf-8'))
assert len({x['url'] for x in media['assets']})==len(media['assets'])
assert media['kitIntegrity']['status']=='integrity-confirmed'
rights=json.loads((root/'rights-evidence.json').read_text(encoding='utf-8'))
assert isinstance(rights['authorizedPublicMirrors'],list)
assert '再配布' in next(x for x in rights['evidence'] if x['sourceId']=='342')['clauseFragment']
assert (root/'media.html').is_file() and (root/'rights.html').is_file()
print('Official media records checked:',len(media['assets']))

credits=json.loads((root/'source-attribution.json').read_text(encoding='utf-8'))
assert set(credits['bySource']) <= {r['id'] for r in rows}
assert (root/'credits.html').is_file()
assert next(t for t in terms if t['id']=='equipment_category.0')['ru']=='Одноручный меч'
assert reader['片手剣']=='Одноручный меч'
print('Attribution records checked:',len(credits['bySource']))

views=json.loads((root/'view-index.json').read_text(encoding='utf-8'))
assert len(views)==len(rows)
assert len(list((root/'translated').glob('*.html')))==len(rows)
local=json.loads((root/'localization-index.json').read_text(encoding='utf-8'))['pages']
ready={e['sourceId'] for e in local}
assert {x['id'] for x in views if x['mode']=='local-reviewed'}==ready
assert all(x['localPath']==('localized/'+x['id']+'.html' if x['id'] in ready else None) for x in views)
assert len(list((root/'localized').glob('*.html')))==len(ready)
for p in [root/'index.html',root/'library.html',root/'official.html',root/'fansites.html',root/'catalog.html',root/'queue.html',* (root/'sites').glob('*.html'),* (root/'translated').glob('*.html')]:
    content=p.read_text(encoding='utf-8')
    assert 'translate.yandex.ru/translate?' not in content and 'translate.google.com/translate?' not in content,p
    assert 'reader-links.js' not in content,p
assert ('id="no-localizations"' in (root/'index.html').read_text(encoding='utf-8')) == (not ready)
assert any(x['archiveHtmlRetrieved'] for x in views)
print('Russian source-view routes:',len(views))

nav=json.loads((root/'fan-child-navigation.json').read_text(encoding='utf-8'))
assert nav['sites'] and len({x['id'] for x in nav['sites']})==len(nav['sites'])
assert sum(len(x['pages']) for x in nav['sites'])>=100
assert all(len({p['url'] for p in s['pages']})==len(s['pages']) for s in nav['sites'])
assert sum(x.get('integrity',{}).get('status')=='integrity-confirmed' for x in media['assets'])>=20
print('Fan child links:',sum(len(x['pages']) for x in nav['sites']))

nav=json.loads((root/'fan-child-navigation.json').read_text(encoding='utf-8'))
assert nav['probeCounts']['checked']==90
assert nav['probeCounts']['inPeriod']==19
assert sum(p.get('status')=='snapshot-reported' for x in nav['sites'] for p in x['pages'])==19
print('Dated fan child snapshots:',nav['probeCounts']['inPeriod'])

probes=json.loads((root/'translation-provider-evidence.json').read_text(encoding='utf-8'))
assert len(probes['probes'])==4 and not any(x['confirmedRu'] for x in probes['probes'])
assert (root/'translation-status.html').is_file()
print('Translation provider probes checked:',len(probes['probes']))
