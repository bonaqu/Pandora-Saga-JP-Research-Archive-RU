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
assert next(x for x in terms if x['id']=='race.2')['ru']=='Дворф'
assert next(x for x in terms if x['id']=='racial_skill.2.1')['ru']=='Дух дворфа'
print('Terminology crosswalk checked:',len(terms))
assert len({r['id'] for r in rows})==len(rows)
print('All internal links and source IDs checked:',len(rows))

reader=json.loads((root/'reader-terms.json').read_text(encoding='utf-8'))
assert reader['マルチショット']=='Пятикратный выстрел' and reader['スナイパー']=='Стрелок'
assert not (root/'reader-extension.zip').exists() and (root/'reader.html').is_file()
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
from publication_manifest import verify_publication
publication=verify_publication(lambda p:(root/p).read_bytes(),json.loads((root/'release.json').read_text(encoding='utf-8')))
actual_local={p.relative_to(root).as_posix() for folder in ('localized','local-content') for p in (root/folder).rglob('*') if p.is_file()}
assert actual_local=={f['path'] for f in publication['files'] if f['path'].startswith(('localized/','local-content/'))}
print('Public reader and localization manifest:',publication['localizedPages'],'editions,',len(publication['files']),'files checked')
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

# Exercise the nonempty local-edition path with original synthetic test content.
# Fixtures are temporary, never part of the production localization counter.
from tempfile import TemporaryDirectory
from localization import load, publish
from html import escape
with TemporaryDirectory() as tmp:
    base=Path(tmp);(base/'data').mkdir();(base/'localized-content'/'test').mkdir(parents=True)
    target=base/'out';target.mkdir()
    source={'id':'1','url':'https://example.jp/test','category':'Симуляторы','ru':'Тест'}
    e={'sourceId':'1','originalUrl':source['url'],'review':'full-ru-reviewed','translationMethod':'editorial','permissionEvidence':'Original synthetic fixture written for this test','file':'test/index.html','assets':['test/style.css']}
    manifest=base/'data'/'localized-pages.json'
    manifest.write_text(json.dumps({'version':1,'pages':[e]}),encoding='utf-8')
    content=base/'localized-content'/'test'/'index.html'
    valid='<!doctype html><html lang="ru"><head><link rel="stylesheet" href="style.css"></head><body><h1>Проверочная русская страница</h1></body></html>'
    content.write_text(valid,encoding='utf-8')
    (content.parent/'style.css').write_text('body { color: black }',encoding='utf-8')
    def put_test(path,body):
        dest=target/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(body,encoding='utf-8')
    result=load(base,[source])
    publish(base,target,result,[source],put_test,lambda title,body,depth:body,escape)
    assert 'sandbox="allow-same-origin allow-top-navigation-by-user-activation"' in (target/'localized'/'1.html').read_text(encoding='utf-8')
    assert (target/'local-content'/'test'/'style.css').is_file()
    assert 'Content-Security-Policy' in (target/'local-content'/'test'/'index.html').read_text(encoding='utf-8')
    for invalid in [valid.replace('lang="ru"','lang="ja"'),valid.replace('style.css','https://example.jp/style.css'),valid.replace('</body>','<script>alert(1)</script></body>')]:
        content.write_text(invalid,encoding='utf-8')
        try:load(base,[source])
        except AssertionError:pass
        else:raise AssertionError('Invalid local edition accepted')
print('Synthetic local-edition acceptance and rejection checked')

# The first real local edition preserves the article's hierarchy and terminology.
if '428' in ready:
    p=root/'local-content/wikipedia/pandora.html'
    class WikiChecks(HTMLParser):
        def __init__(self):super().__init__();self.jobs=[];self.races=[];self.ids=set()
        def handle_starttag(self,tag,attrs):
            a=dict(attrs)
            if 'data-job' in a:self.jobs.append(a['data-job'])
            if 'data-race' in a:self.races.append(a['data-race'])
            if 'id' in a:self.ids.add(a['id'])
    parser=WikiChecks();parser.feed(p.read_text(encoding='utf-8'))
    assert len(parser.jobs)==len(set(parser.jobs))==60
    assert len(parser.races)==len(set(parser.races))==6
    assert {'overview','history','races','jobs','nations','pvp','incident','references','wars','practice','areas','ref1','ref2','ref3'}<=parser.ids
    edition=next(x for x in local if x['sourceId']=='428')
    assert edition['revisionId']==110690313 and edition['license']=='CC BY-SA 4.0'
    assert any(x['sourceId']=='428' for x in rights['authorizedPublicMirrors'])
    html=p.read_text(encoding='utf-8')
    from html import escape as escape_html
    for t in terms:
        if t['category'] in ('race','job'):
            assert escape_html(t['ru']) in html,t['jp']
    assert html.count('class="provisional"')==32
    print('Wikipedia: all 60 professions, 6 races, sections and attribution checked')
    for place in edition['terminologyEvidence']['placeMappings']:
        # In running Russian text the location may be inflected.
        assert place['ru'].lower() in html.lower() or (place['id']=='1001004' and 'Астира' in html) or (place['id']=='2004001' and 'пустыне Химурарту' in html) or (place['id']=='2003001' and 'Долине Нельштадт' in html),place

# Linked publisher pages are historical context, not independent site mirrors.
for rid,filename,sections,rev in [('429','willoo.html',{'history','works','mmorpg','mobile','references','related'},111778967),('430','rosso.html',{'history','ngc','terra','warp','gonzo-online','gonzo','rosso','services','ended','related','references','materials','external'},110292744)]:
    if rid not in ready:continue
    edition=next(x for x in local if x['sourceId']==rid)
    assert edition['topic']=='publisher-history' and edition['revisionId']==rev
    assert any(x['sourceId']==rid and x['scope']=='article-text' for x in rights['authorizedPublicMirrors'])
    p=root/'local-content/wikipedia'/filename
    parser=WikiChecks();parser.feed(p.read_text(encoding='utf-8'))
    assert sections<=parser.ids
    content=p.read_text(encoding='utf-8')
    assert '../../localized/428.html' in content and 'target="_top"' in content
    assert 'CC BY-SA 4.0' in content
print('Linked Japanese publisher history pages checked')

# Historic observations: arithmetic and source identities; never assert OS parity.
analysis=json.loads((root/'measurement-analysis.json').read_text(encoding='utf-8'))
series=analysis['series']
ids={r['id'] for r in rows}
assert len(series)==6
assert all(s['status']=='historical-player-observation' and s['sourceId'] in ids for s in series)
assert all(len(row)==len(s['columns']) for s in series for row in s['rows'])
assert {s['sourceId'] for s in series}=={'431','432','433','147'}
base=series[0]['rows'][0][5]
assert sum(row[1] for row in series[0]['rows'])==100
for bonus,n,total,lo,hi,mean,change,expected,residual in series[0]['rows']:
    assert lo<=mean<=hi and abs(total/n-mean)<0.011
    assert abs(change-(mean/base-1)*100)<0.011
    assert abs(expected-base*(1+bonus/100))<0.011
    assert abs(residual-(mean-base*(1+bonus/100)))<0.011
for level,lo,hi,final_lo,final_hi,delta_lo,delta_hi in series[4]['rows']:
    assert (final_lo,final_hi)==(31+lo,31+hi)
    assert (delta_lo,delta_hi)==(lo-8,hi-20)
assert 'Полных публичных зеркал с подтверждёнными правами:' not in (root/'rights.html').read_text(encoding='utf-8')
print('Historical analysis: six independent series, arithmetic and evidence links checked')

# 2013 historical class names, deliberately not promoted to confirmed OS/RU IDs.
import collections
fourth=json.loads((root/'historical-fourth-jobs.json').read_text(encoding='utf-8'))
jobs=fourth['rows']
assert len(jobs)==len({x['jp'] for x in jobs})==len({x['en'] for x in jobs})==32
assert len(collections.Counter(x['parent']['crosswalkId'] for x in jobs))==16
assert set(collections.Counter(x['parent']['crosswalkId'] for x in jobs).values())=={2}
termmap={x['id']:x for x in terms}
wiki=(root/'local-content/wikipedia/pandora.html').read_text(encoding='utf-8')
for x in jobs:
    p=termmap[x['parent']['crosswalkId']]
    assert p['category']=='job' and p['jp']==x['parent']['jp'] and p['ru']==x['parent']['ru'] and x['parent']['osParentId'] in p['osIds']
    assert x['jpEnStatus']=='confirmed-in-2013-publisher-interview' and x['ruStatus']=='provisional' and not x['osIds']
    assert x['evidenceSourceId']=='394' and ('data-original-en="'+x['en']+'"') in wiki
assert len(rights['permissionContacts'])==2 and all(x['status']=='draft-not-sent' for x in rights['permissionContacts'])
assert 'НЕ отправлены' in (root/'permission-requests.md').read_text(encoding='utf-8')
assert (root/'fourth-jobs.html').is_file()
print('32 historical JP/EN class labels; 16 parents; no invented fourth-tier IDs; permission drafts unsent')

archive_probe=json.loads((root/'archive-evidence.json').read_text(encoding='utf-8'))
notice_probe={x['id']:x for x in archive_probe['results'] if x['id'] in ('442','443','444')}
assert set(notice_probe)=={'442','443','444'}
assert all(notice_probe[i]['status']=='no-snapshot-reported' and len(notice_probe[i]['attempts'])==3 for i in ('442','443'))
assert notice_probe['444']['snapshot']['timestamp']=='20130507123015' and notice_probe['444']['htmlRetrieved']

# Reader-facing navigation contains released editions and clearly marked local archive entry points.
for p in [root/'index.html',root/'library.html',*(root/'localized').glob('*.html')]:
    content=p.read_text(encoding='utf-8')
    nav=content.split('<nav aria-label="Основная навигация">',1)[1].split('</nav>',1)[0]
    assert 'Исследование' not in nav and 'queue.html' not in nav and 'catalog.html' not in nav,p
    assert 'Служебная очередь восстановления' in content,p
home=(root/'index.html').read_text(encoding='utf-8')
assert 'Полных локальных страниц об игре: '+str(sum(x.get('topic')!='publisher-history' for x in local)) in home
assert 'Связанных исторических статей: '+str(sum(x.get('topic')=='publisher-history' for x in local)) in home
assert 'id="research-tools"' in (root/'queue.html').read_text(encoding='utf-8')
assert 'href="private-review.html"' in home
assert 'href="archive-catalog.html"' in home
assert 'id="site-chooser"' in home and 'Публичные переводы' in home and 'личный архив' in home
from archive_catalog import validate_catalog,reader_site_groups
catalog=json.loads((root/'archive-catalog.json').read_text(encoding='utf-8'))
validate_catalog(catalog,json.loads((Path(__file__).resolve().parents[1]/'data'/'assembly-progress.json').read_text(encoding='utf-8')))
for label,sites in reader_site_groups(catalog):
    assert all('private-review.html#site='+x['id'] in home for x in sites)
assert {x['scope'] for x in catalog['pages'] if 'private-review.html#site='+x['id'] in home}=={x['scope'] for x in catalog['pages']}
catalog_html=(root/'archive-catalog.html').read_text(encoding='utf-8')
assert catalog_html.count('class="archive-catalog-entry"')==len(catalog['pages'])
assert all('private-review.html#page='+r['id'] in catalog_html for r in catalog['pages'])
private_reader=(root/'private-review.html').read_text(encoding='utf-8')
assert 'id="private-review-file"' in private_reader and 'sandbox="allow-same-origin"' in private_reader
assert 'allow-scripts' not in private_reader and 'не отправляется на сервер' in private_reader
assert (root/'private-review.js').is_file()
assert 'id="private-review-body-search"' in private_reader and 'id="private-review-version"' in private_reader
assert 'id="private-review-auto-save"' in private_reader and 'id="private-review-update-status"' in private_reader
assert 'id="site-chooser-search"' in home
from publish_reader_release import validate_release,verify_catalog_binding
published_reader=validate_release(root/'reader-release')
verify_catalog_binding(published_reader,json.loads((root/'archive-catalog.json').read_text(encoding='utf-8')))
import hashlib
for name in ('reader-cloud.js','private-review.js'):
    assert name+'?v='+hashlib.sha256((root/name).read_bytes()).hexdigest()[:16] in private_reader
assert published_reader==validate_release(Path(__file__).resolve().parents[1]/'data'/'reader-release')
assert 'id="reader-cloud-key"' in private_reader and (root/'reader-cloud.js').is_file()
assert not (root/'reader-public.pem').exists()
assert not (root/'review-manifest.json').exists() and not (root/'raw_import').exists()
def check_latest_official_entry(assembly,catalog,output):
    """Bind the observed late official entry to this actual public shell."""
    if not assembly.get('derivedHeader2020'):
        return
    import hashlib
    from archive_catalog import reader_site_groups
    audit=assembly['encryptedReaderAudit']
    entry=audit['defaultOfficialEntry']
    assert entry['version']==1 and entry['status']=='verified-latest-usable-official-home-entry'
    # R51 evidence is for the original document. Verify it verbatim, then
    # require the current entry and its twin to be the exact portal transform.
    original=output/'classic.html'
    if original.is_file():
        from official_release import landing
        merged=landing(original.read_text(encoding='utf-8')).encode('utf-8')
        assert (output/'index.html').read_bytes()==(output/'library.html').read_bytes()==merged
    else:
        original=output/'index.html'
    assert entry['entryDocumentSha256']==hashlib.sha256(original.read_bytes()).hexdigest()
    catalog_sha=hashlib.sha256((output/'archive-catalog.json').read_bytes()).hexdigest()
    assert entry['catalogSha256']==audit['catalogSha256']==catalog_sha
    required_shell={'private-review.html','private-review.js','reader-cloud.js','nav.js','style.css','archive-catalog.json'}
    assert set(audit['shellFiles'])==required_shell
    for name in required_shell:
        assert audit['shellFiles'][name]==hashlib.sha256((output/name).read_bytes()).hexdigest(),name
    for key in ('cardClickPassed','configuredEntryPassed','unlockedLatestPassed','readerHomeButtonPassed'):
        assert entry[key] is True,key
    candidates=[row for row in catalog['pages'] if row['scope']=='pandorasaga.com/'
                and row['status']=='translated' and row['limited'] is False
                and row.get('officialRoute') in ('http://pandorasaga.com/index.action','https://pandorasaga.com/index.action')]
    assert candidates
    assert type(entry['usableHomeCandidatesChecked']) is int and entry['usableHomeCandidatesChecked']==len(candidates)
    selected=min(candidates,key=lambda row:(-int(row['capture']),row['placeholders'],row['id']))
    assert entry['selectedCapture']==selected['capture']
    configured=[row for _,rows in reader_site_groups(catalog) for row in rows if row['scope']=='pandorasaga.com/']
    assert len(configured)==1 and configured[0]['id']==selected['id']
    assert 'private-review.html#site='+selected['id'] in (output/'index.html').read_text(encoding='utf-8')
check_latest_official_entry(json.loads((Path(__file__).resolve().parents[1]/'data'/'assembly-progress.json').read_text(encoding='utf-8')),catalog,root)
from official_release import check as check_portal_release
check_portal_release(root)
print('Game-first reader navigation and separate context counter checked')

# The portal preview is never counted as a complete localized edition.
preview=json.loads((root/'portal-preview/index.json').read_text(encoding='utf-8'))
assert preview['status']=='navigation-preview-not-localized'
assert len(preview['sections'])==7
assert all(x['localPath'] is None or x['sourceId'] in ready for x in preview['records'])
for key in preview['sections']:
    p=root/'portal-preview'/ (key+'.html')
    text=p.read_text(encoding='utf-8')
    assert 'МАКЕТ' in text and 'crest.svg' in text and 'style.css' in text
    parser=Links();parser.feed(text)
    assert all(not urlsplit(x).scheme and not urlsplit(x).netloc for x in parser.links),p
for p in (root/'localized').glob('*.html'):
    parser=Links();parser.feed(p.read_text(encoding='utf-8'))
    assert all(not urlsplit(x).scheme and not urlsplit(x).netloc for x in parser.links),p
for p in (root/'local-content/wikipedia').glob('*.html'):
    parser=Links();parser.feed(p.read_text(encoding='utf-8'))
    assert all('/pages/' not in x for x in parser.links),p
print('Seven local portal preview routes, static CSS/SVG and local-only reader links checked')

audit=json.loads((root/'portal-resource-audit.json').read_text(encoding='utf-8'))
assets=audit['notice']['assets']
assert len(assets)==len({x['url'] for x in assets})==audit['notice']['resourceCount']==41
from collections import Counter
assert Counter(x['status'] for x in assets)=={'signature-confirmed':9,'unresolved':20,'external-not-fetched':11,'dynamic-login-not-fetched':1}
assert all(len(x['sha256'])==64 and x['bytes']>0 and '2007'<=x['timestamp'][:4]<='2020' for x in assets if x['status']=='signature-confirmed')
assert Counter(x['format'] for x in assets if x['status']=='signature-confirmed')=={'js':5,'css':2,'ico':1,'png':1}
assert audit['campaign']['status']=='retrieved' and not audit['campaign']['catalogueLinks'] and not audit['campaign']['candidateProbes']
assert '№3577' in (root/'portal-audit.html').read_text(encoding='utf-8')
assert json.loads((root/'registered-fansites.json').read_text(encoding='utf-8'))['campaign3577']['confirmedFanSites']==0
print('41 notice resource links accounted for; 9 signatures confirmed; campaign separate from fan catalogue')

assert not (root/'raw_import').exists()
assert not any('raw_import' in p.parts for p in root.rglob('*'))
news=(root/'portal-preview/news/6729.html').read_text(encoding='utf-8')
assert 'Не полный перевод' in news and '双乾ヘヴンスソード' in news and '双坤グランドソード' in news
assert '444' not in ready

provisional=json.loads((root/'provisional-import-terms.json').read_text(encoding='utf-8'))
assert provisional['status']=='editorial-provisional-not-game-id-confirmed' and len(provisional['rows'])==6

for section,count in [('races',18),('classes',16),('overview',6),('wars',10),('beginner',14)]:
    p=root/'portal-preview'/ (section+'.html')
    assert p.read_text(encoding='utf-8').count('<td>')>=count*2
print('Historical portal tables present; no mirror status promotion')

# Historical progression tables are factual data, not a fully localized page.
for value in ('ВЫН — выносливость','ЛВК — ловкость','Дерево веток умений','Освоенность (вложенные очки) / предел'):
    assert value in (root/'portal-preview/beginner.html').read_text(encoding='utf-8'),value
for value in ('27.08.2009','21:30 / 22:30','19.05.2008'):
    assert value in (root/'portal-preview/news.html').read_text(encoding='utf-8'),value
assert 'Автоматически' in (root/'portal-preview/wars.html').read_text(encoding='utf-8')

progress=json.loads((root/'cloud-progress.json').read_text(encoding='utf-8'))
assert progress['publication']['gameArticles']+progress['publication']['relatedArticles']==len(ready)
expected_editorial=json.loads((Path(__file__).resolve().parents[1]/'data/editorial-progress.json').read_text(encoding='utf-8'))
groups=expected_editorial['groups']
assert len({g['report'] for g in groups})==len(groups)
assert all(type(g[k]) is int and g[k]>=0 for g in groups for k in ('html','nodes'))
assert progress['privatePrepared']['html']==sum(g['html'] for g in groups)
assert progress['privatePrepared']['nodes']==sum(g['nodes'] for g in groups)
assembly=progress['offlineAssembly']
assert assembly['status']=='private-offline-assembly-not-publication'
assert len(assembly['sourceRunIds'])==len(set(assembly['sourceRunIds']))
assert all(x.isdigit() for x in assembly['sourceRunIds'])
# Direct recovery identifiers are content addresses, never Actions run IDs.
import re
direct_sources=assembly.get('directSources',[])
assert isinstance(direct_sources,list)
assert assembly.get('directSourcePackages',0)==len(direct_sources)
assert assembly.get('cloudSourcePackages',len(assembly['sourceRunIds']))==len(assembly['sourceRunIds'])
assert len({r['sourceId'] for r in direct_sources})==len(direct_sources)
for direct in direct_sources:
    assert set(direct)=={'sourceId','kind','sha256','bytes','records','formats','rawBytes','samePathSchemeRedirects','uniquePayloads'}
    assert direct['kind']=='direct-archive-recovery'
    assert re.fullmatch(r'[0-9a-f]{64}',direct['sha256']) and direct['sourceId']=='local-'+direct['sha256']
    assert all(type(direct[k]) is int and direct[k]>0 for k in ('bytes','records','rawBytes','uniquePayloads'))
    assert set(direct['formats'])<=set(('html','image','css','font'))
    assert all(type(n) is int and n>0 for n in direct['formats'].values())
    assert sum(direct['formats'].values())==direct['records']
    assert direct['uniquePayloads']<=direct['records']
    assert type(direct['samePathSchemeRedirects']) is int and 0<=direct['samePathSchemeRedirects']<=direct['records']
if direct_sources:
    retained=assembly['directSourceRetention']
    assert retained['version']==1 and retained['status']=='verified-ciphertext-and-manifest-retained'
    assert re.fullmatch(r'[0-9a-f]{40}',retained['commit'])
    assert retained['directSourcePackages']==len(direct_sources)
    assert retained['derivedPresentationPackages']==sum(r['kind']=='static-flash-presentation' for r in retained['packages'])
    assert retained.get('localizedImagePresentationPackages',0)==sum(r['kind']=='localized-official-image-presentation' for r in retained['packages'])
    assert retained.get('localizedHeaderPresentationPackages',0)==sum(r['kind']=='localized-official-header-presentation' for r in retained['packages'])
    assert {r['sourceSha256'] for r in retained['packages'] if r['kind']=='direct-archive-recovery'}=={r['sha256'] for r in direct_sources}
    assert len({r['sourceSha256'] for r in retained['packages']})==len(retained['packages'])
    for package in retained['packages']:
        assert package['kind'] in ('direct-archive-recovery','static-flash-presentation','localized-official-image-presentation','localized-official-header-presentation')
        assert re.fullmatch(r'[0-9a-f]{64}',package['sourceSha256'])
        assert package['manifest']=='raw-wayback-dump/direct-sources/source-'+package['sourceSha256']+'/manifest.json'
        assert re.fullmatch(r'[0-9a-f]{64}',package['ciphertextSha256'])
        assert type(package['ciphertextBytes']) is int and package['ciphertextBytes']>0
        assert package['encryptedParts']==(package['ciphertextBytes']+262143)//262144
    assert retained['note']
for group in groups:
    if group['report'].startswith('raw-wayback-dump/editorial/batch-local-'):
        assert group['sourceType']=='direct-archive-recovery'
        assert any(group['report'].startswith('raw-wayback-dump/editorial/batch-'+r['sourceId']+'-') for r in direct_sources)
assert assembly['comparedHtml']<=assembly['formats']['html']
assert assembly['improvedHtml']+assembly['worsenedHtml']<=assembly['comparedHtml']
review=assembly['privateReview']
assert review['appliedHtml']+review['notAppliedInThisReview']==assembly['formats']['html']
assert review['changedSourceHash']<=review['appliedHtml']
assert review['manualLineEndingReviewHtml']<=review['changedSourceHash']
assert review['nodes']<=progress['privatePrepared']['nodes']
assert review['failedEditorialBundles']==0
nav=review.get('navigation',{})
if 'fragmentLinks' in nav:
    assert all(type(nav[k]) is int and nav[k]>=0 for k in ('fragmentLinks','resolvedFragments','missingFragments','textFragmentDirectives','pagesWithMissingFragments'))
    assert nav['fragmentLinks']==nav['resolvedFragments']+nav['missingFragments']+nav['textFragmentDirectives']
    assert nav['pagesWithMissingFragments']<=min(assembly['formats']['html'],nav['missingFragments'])
if 'assetDecodeAudit' in review:
    asset_audit=review['assetDecodeAudit']
    assert asset_audit['version']==1 and asset_audit['status']=='offline-asset-decode-only'
    assert asset_audit['assemblySha256']==assembly['privateArchiveSha256']
    assert asset_audit['reviewSha256']==review['navigation']['archiveSha256']
    assert asset_audit['pages']==assembly['formats']['html']
    assert asset_audit['images']==assembly['formats'].get('image',0)
    assert asset_audit['fonts']==assembly['formats'].get('font',0)
    assert asset_audit['css']==assembly['formats'].get('css',0)
    assert asset_audit['assets']==sum(asset_audit[k] for k in ('images','fonts','css'))
    assert asset_audit['placeholderFiles']==assembly['scopes']
    assert 0<=asset_audit['onePixelImages']<=asset_audit['images']
    assert asset_audit['bytesChecked']>0
    assert asset_audit.get('derivedAssets',0)==asset_audit.get('derivedImages',0)+asset_audit.get('derivedCss',0)
    assert type(asset_audit.get('derivedImages',0)) is int and asset_audit.get('derivedImages',0)>=0
    assert type(asset_audit.get('derivedCss',0)) is int and asset_audit.get('derivedCss',0)>=0
    if 'derivedKinds' in asset_audit:
        assert all(type(count) is int and count>0 for count in asset_audit['derivedKinds'].values())
        assert sum(asset_audit['derivedKinds'].values())==asset_audit.get('derivedAssets',0)
        assert sum(asset_audit['derivedKinds'].get(kind,0) for kind in ('localized-official-css','retained-official-template-css'))==asset_audit.get('derivedCss',0)
    assert type(asset_audit.get('derivedBytesChecked',0)) is int and asset_audit.get('derivedBytesChecked',0)>=0
    assert bool(asset_audit.get('derivedAssets',0))==bool(asset_audit.get('derivedBytesChecked',0))
if 'browserAudit' in review:
    browser=review['browserAudit']
    assert browser['version']==1
    assert browser['status'] in ('offline-browser-blocked','offline-browser-incomplete','offline-browser-preflight-only','offline-browser-render-only')
    assert browser['reviewSha256']==review['navigation']['archiveSha256']
    assert browser['expectedPages']==assembly['formats']['html']
    assert type(browser['renderedPages']) is int and 0<=browser['renderedPages']<=browser['expectedPages']
    assert browser['inventoryAssetFiles']==review['assetDecodeAudit']['assets']+review['assetDecodeAudit']['placeholderFiles']+review['assetDecodeAudit'].get('derivedAssets',0)
    if browser['status']=='offline-browser-render-only':assert browser['renderedPages']==browser['expectedPages']
    if browser['status']=='offline-browser-preflight-only':assert browser['renderedPages']==0
    if browser['status']=='offline-browser-blocked':assert browser['reason']=='ERR_BLOCKED_BY_ADMINISTRATOR'
    assert browser['note']
def check_viewer_audit(audit,archive_sha,pages):
    required={'version','status','reviewSha256','viewerScriptSha256','chromium','viewport','renderedPages','totals','limitations'}
    catalog_fields={'catalogSha256','catalogPages'}
    assert set(audit) in (required,required|catalog_fields)
    assert audit['version']==1 and audit['status']=='offline-private-reader-render-only'
    assert audit['reviewSha256']==archive_sha and audit['renderedPages']==pages
    assert audit['viewerScriptSha256']==hashlib.sha256((root/'private-review.js').read_bytes()).hexdigest()
    if 'catalogSha256' in audit:
        assert audit['catalogSha256']==hashlib.sha256((root/'archive-catalog.json').read_bytes()).hexdigest()
        assert type(audit['catalogPages']) is int and audit['catalogPages']==pages
    assert audit['chromium'] and audit['limitations']
    assert set(audit['viewport'])=={'width','height'} and all(type(n) is int and n>0 for n in audit['viewport'].values())
    totals=audit['totals']
    assert set(totals)=={'externalRequests','missingLocalRequests','pageErrors','failedImages','failedRetainedStylesheets','pagesWithHorizontalOverflow','officialContentJumpPages','fc2BannerClosePages'}
    assert all(type(n) is int and n>=0 for n in totals.values())
    assert all(totals[k]==0 for k in ('externalRequests','missingLocalRequests','pageErrors','failedImages','failedRetainedStylesheets'))
    assert all(totals[k]<=pages for k in ('pagesWithHorizontalOverflow','officialContentJumpPages','fc2BannerClosePages'))
if 'viewerAudit' in review:check_viewer_audit(review['viewerAudit'],review['navigation']['archiveSha256'],assembly['formats']['html'])
if 'workload' in review:
    w=review['workload']
    assert w['sourceNodes']==review['nodes']+w['untranslatedNodes']
    assert w['untranslatedHtml']==review['notAppliedInThisReview']
    assert 0<=w['limitedUntranslatedHtml']<=w['untranslatedHtml']
    assert 0<=w['limitedUntranslatedNodes']<=w['untranslatedNodes']
    if 'limitedTranslatedHtml' in w:
        assert 0<=w['limitedTranslatedHtml']<=review['appliedHtml']
        assert 0<=w['limitedTranslatedNodes']<=review['nodes']
        assert (w['limitedTranslatedHtml']==0)==(w['limitedTranslatedNodes']==0)
if 'editorialReuse' in review:
    reuse=review['editorialReuse']
    assert reuse['version']==1 and reuse['status']=='private-suggestions-only'
    assert reuse['reviewSha256']==review['navigation']['archiveSha256']
    assert reuse['authenticatedBundles']==review['verifiedEditorialBundles']
    assert reuse['pageCount']==review['notAppliedInThisReview']
    assert reuse['nodes']==review['workload']['untranslatedNodes']
    assert all(type(reuse[k]) is int and reuse[k]>=0 for k in ('unanimous','conflicting','unmatched'))
    assert reuse['nodes']==reuse['unanimous']+reuse['conflicting']+reuse['unmatched']
    assert reuse['note']
previous=assembly.get('previousReview')
if previous and 'navigation' in previous:
    assert previous['navigation']['cleanedPages']==previous['assembledHtml']
    assert previous['appliedHtml']+previous['notAppliedInThisReview']==previous['assembledHtml']
if 'reproducibility' in assembly:
    rep=assembly['reproducibility']
    assert rep['version'] in (1,2)
    assert rep['sourcePackages']==len(assembly['sourceRunIds'])+len(direct_sources)
    if rep['version']==2:
        assert rep['cloudSourcePackages']==len(assembly['sourceRunIds'])
        assert rep['directSourcePackages']==len(direct_sources)
        assert rep['localStaticSourcePackages']==1
        assert rep['extendedSourcePackages']==rep['sourcePackages']+rep['localStaticSourcePackages']
    assert rep['editorialBundles']==review['verifiedEditorialBundles']
    assert rep['assemblyRuns']>=2 and rep['reviewRuns']>=2
    assert rep['assemblySha256']==assembly['privateArchiveSha256']
    assert rep['reviewSha256']==review['navigation']['archiveSha256']
    assert all(rep[k] for k in ('python','zlib','beautifulsoup','note'))
if 'localStaticPilot' in assembly:
    pilot=assembly['localStaticPilot']
    assert pilot['version']==1 and pilot['status']=='private-local-static-pilot'
    assert all(len(pilot[k])==64 and all(ch in '0123456789abcdef' for ch in pilot[k]) for k in ('sourceSha256','supplementSha256','baseAssemblySha256','baseReviewSha256','assemblySha256','reviewSha256'))
    assert pilot['localSourcePackages']==1 and pilot['cloudSourcePackages']>0
    assert pilot['addedImages']+pilot['addedCss']==pilot['secondSourceMatches']
    overlap_images=pilot.get('overlapImages',0)
    overlap_css=pilot.get('overlapCss',0)
    assert type(overlap_images) is int and 0<=overlap_images<=pilot['addedImages']
    assert type(overlap_css) is int and 0<=overlap_css<=pilot['addedCss']
    assert pilot['rawBytes']>0 and pilot['decodedAssets']==pilot['baseDecodedAssets']+pilot['addedImages']+pilot['addedCss']-overlap_images-overlap_css
    assert 0<=pilot['translatedHtml']<=pilot['html']
    assert 0<=pilot['officialPlaceholderAfter']<=pilot['officialPlaceholderBefore']<=pilot['placeholderBefore']
    assert 0<=pilot['placeholderAfter']<=pilot['placeholderBefore']
    assert pilot['placeholderBefore']-pilot['placeholderAfter']==pilot['officialPlaceholderBefore']-pilot['officialPlaceholderAfter']
    assert pilot['stylesheetAfter']>=pilot['stylesheetBefore'] and pilot['missingLocalTargets']==0
    assert pilot['supplementRuns']>=2 and pilot['assemblyRuns']>=2 and pilot['reviewRuns']>=2
    assert pilot['browserPreflightPages']==pilot['html']
    assert type(pilot['browserRenderedPages']) is int and 0<=pilot['browserRenderedPages']<=pilot['html']
    if pilot['browserRenderedPages']:
        browser=pilot['browserAudit']
        assert browser['version']==1 and browser['status']=='offline-browser-render-only'
        assert browser['reviewSha256']==pilot['reviewSha256']
        assert browser['expectedPages']==browser['renderedPages']==pilot['browserRenderedPages']==pilot['html']
        assert browser['inventoryAssetFiles']==pilot['decodedAssets']+assembly['scopes']+pilot.get('derivedImages',0)+pilot.get('derivedCss',0) and browser['chromium']
        assert browser['note']
    if 'viewerAudit' in pilot:check_viewer_audit(pilot['viewerAudit'],pilot['reviewSha256'],pilot['html'])
    if pilot['baseReviewSha256']==review['navigation']['archiveSha256']:
        assert pilot['baseAssemblySha256']==assembly['privateArchiveSha256']
        assert pilot['cloudSourcePackages']==len(assembly['sourceRunIds'])
        assert pilot.get('directSourcePackages',0)==len(direct_sources)
        if direct_sources:assert pilot['baseSourcePackages']==len(assembly['sourceRunIds'])+len(direct_sources)
        assert pilot.get('baseDerivedImages',0)==review['assetDecodeAudit'].get('derivedImages',0)
        assert pilot.get('baseDerivedCss',0)==review['assetDecodeAudit'].get('derivedCss',0)
        assert pilot['translatedHtml']==review['appliedHtml'] and pilot['html']==assembly['formats']['html']
        assert pilot['placeholderBefore']==review['visual']['placeholderImages']
        assert pilot['stylesheetBefore']==review['visual']['stylesheetLinks']
        assert pilot['emptyCssBefore']==review['visual']['emptyCssReferences']
        assert pilot['baseDecodedAssets']==review['assetDecodeAudit']['assets']
    assert len(pilot['retainedCommit'])==40 and all(ch in '0123456789abcdef' for ch in pilot['retainedCommit'])
    assert len(pilot['ciphertextSha256'])==64 and all(ch in '0123456789abcdef' for ch in pilot['ciphertextSha256'])
    assert pilot['ciphertextBytes']>0 and pilot['encryptedParts']==(pilot['ciphertextBytes']+262143)//262144
    assert pilot['note']
assert ('Подготовлено русских HTML в текущей приватной сборке: '+str(review['appliedHtml'])+' / '+str(assembly['formats']['html'])) in home
if 'topicAudit' in assembly:
    topic=assembly['topicAudit']
    evidence=json.loads((Path(__file__).resolve().parents[1]/topic['source']).read_text(encoding='utf-8'))
    assert evidence['version']==1 and evidence['scope']=='mmofan.blog39.fc2.com/'
    assert topic['quarantinedCaptures']==len(evidence['reviewedUnrelated'])
    assert topic['retainedDiscoveryUrls']==len(set(evidence['retainedDiscoveryUrls']))
    assert topic['quarantinedCaptures']<=assembly['excludedCaptures']
    assert topic['removedUnverifiedDiscoveries']>=0
    assert len({r['url'] for r in evidence['reviewedUnrelated']})==topic['quarantinedCaptures']
    assert all(len(r['sha256'])==64 for r in evidence['reviewedUnrelated'])
if 'slmoonTopicAudit' in assembly:
    topic=assembly['slmoonTopicAudit']
    evidence=json.loads((Path(__file__).resolve().parents[1]/topic['source']).read_text(encoding='utf-8'))
    assert evidence['version']==1 and evidence['scope']=='slmoon.blog21.fc2.com/'
    assert topic['quarantinedCaptures']==len(evidence['reviewedUnrelated'])
    assert topic['retainedDiscoveryUrls']==len(set(evidence['retainedDiscoveryUrls']))
    assert topic['quarantinedCaptures']+assembly['topicAudit']['quarantinedCaptures']<=assembly['excludedCaptures']
    assert topic['removedUnverifiedDiscoveries']>=0
    assert len({r['url'] for r in evidence['reviewedUnrelated']})==topic['quarantinedCaptures']
    assert all(len(r['sha256'])==64 for r in evidence['reviewedUnrelated'])
if 'sharedStaticRecovery' in assembly:
    shared=assembly['sharedStaticRecovery']
    assert 0<shared['scopeCount']<=assembly['scopes']
    assert 0<shared['htmlCount']<=assembly['formats']['html']
    assert 0<shared['uniqueFiles']<=assembly['formats']['image']+assembly['formats']['css']
    assert shared['distinctPageResourceReferences']>=shared['htmlCount']
    assert shared['restoredImageElements']>=0 and shared['restoredStylesheetLinks']>=0

if 'visual' in review:
    v=review['visual']
    assert 0<=v['placeholderImages']<=v['imageElements']
    assert 0<=v['pagesWithPlaceholders']<=min(assembly['formats']['html'],v['placeholderImages'])
    assert 0<=v['missingLocalAssetTargets']<=v['localAssetReferences']
    assert v['missingLocalAssetTargets']==0
    assert v['emptyCssReferences']>=0 and v['stylesheetLinks']>=0
if 'officialHtmlTranslated' in review:
    assert 0<=review['officialHtmlTranslated']<=review['officialHtmlTotal']<=assembly['formats']['html']
    assert review['officialHtmlTranslated']<=review['appliedHtml']
    assert review['officialHtmlTotal']==assembly['visualRecovery']['officialHtmlChecked']
if 'navigation' in review:
    navigation=review['navigation']
    assert navigation['cleanedPages']==assembly['formats']['html']
    assert 0<=navigation['missingLocalHtmlTargets']<=navigation['localHtmlLinks']
    assert 0<=navigation['conflictingEditions']<=review['notAppliedInThisReview']
    assert len(navigation['archiveSha256'])==64
    if 'derivedLocalHtmlLinks' in navigation:
        assert all(type(navigation[k]) is int and navigation[k]>=0 for k in ('originalLocalHtmlLinks','derivedLocalHtmlLinks'))
        assert navigation['localHtmlLinks']==navigation['originalLocalHtmlLinks']+navigation['derivedLocalHtmlLinks']
def check_derived_header_2020(assembly):
    """Keep the final portal header bound to its own retained image and source."""
    if 'derivedHeader2020' not in assembly:return 0
    header=assembly['derivedHeader2020'];review=assembly['privateReview'];pilot=assembly['localStaticPilot']
    assert header['version']==1 and header['status']=='verified-separate-russian-2020-header-presentation'
    source=header['sourceBundleSha256'];original=header['sourceHeaderBundleSha256']
    assert all(isinstance(value,str) and re.fullmatch(r'[0-9a-f]{64}',value) for value in (source,original,header['presentationModuleSha256']))
    assert type(header['reviewedImages']) is int and header['reviewedImages']==1
    assert type(header['derivedImages']) is int and header['derivedImages']==1
    assert header['historicalTextChanged'] is False and header['sourceHeaderFramesPreservedInBundle'] is True
    packages=[row for row in assembly['directSourceRetention']['packages'] if row['kind']=='localized-official-header-presentation' and row['sourceSha256']==source]
    assert len(packages)==1 and header['retainedPackage']==packages[0]
    assert packages[0]['manifest']=='raw-wayback-dump/direct-sources/source-'+source+'/manifest.json'
    assert source!=assembly['derivedHeaderLocalization']['sourceBundleSha256']
    pixels=header['pixelCheck']
    assert set(pixels)=={'maskedPixels','outsidePixels','changedTextPixels','outsideChangedPixels','outsideAlphaChangedPixels'}
    assert all(type(count) is int and count>=0 for count in pixels.values())
    assert 0<pixels['changedTextPixels']<=pixels['maskedPixels']<900*300
    assert pixels['outsidePixels']+pixels['maskedPixels']==900*300
    assert pixels['outsideChangedPixels']==pixels['outsideAlphaChangedPixels']==0
    for mode in ('base','extended'):
        summary=header[mode]
        assert summary['kind']=='localized-header-image' and summary['variant']=='2020'
        assert summary['sourceBundleSha256']==original and summary['localizationBundleSha256']==source
        assert type(summary['reviewedLocalizedImages']) is int and summary['reviewedLocalizedImages']==1
        assert type(summary['pages']) is int and 0<summary['pages']<=review['officialHtmlTotal']
        assert type(summary['localizedPages']) is int and summary['localizedPages']==summary['pages']
        assert all(type(summary[k]) is int and summary[k]>=0 for k in ('addedRussianLabels','unavailableLinks','accountActionsDisabled','externalActionsDisabled'))
        assert summary['addedRussianLabels']>=6*summary['pages']
        assembly_sha=assembly['privateArchiveSha256'] if mode=='base' else pilot['assemblySha256']
        review_sha=review['navigation']['archiveSha256'] if mode=='base' else pilot['reviewSha256']
        assert header['assetAuditBindings'][mode]=={'assemblySha256':assembly_sha,'reviewSha256':review_sha,'officialHeader2020BundleSha256':source}
    assert review['assetDecodeAudit']['officialHeader2020BundleSha256']==source
    control=header['controlTextPreservation']
    assert control==assembly['derivedMediaPresentation']['controlTextPreservation']
    assert control['version']==3 and control['officialHeader2020BundleSha256']==source
    assert control['header2020PagesWithExactReinsertion']==header['extended']['pages']
    assert control['derivedHeader2020LabelsCompared']==header['extended']['addedRussianLabels']
    assert control['header2020AssetsVerified']==1
    assert control['finalReviewSha256']==pilot['reviewSha256']
    assert control['allOrderedTextAndTextAttributesPreserved'] is True and control['allOtherHtmlBytesPreserved'] is True
    return 1

def check_retained_official_styles(assembly):
    """Separate old compatible CSS from current original source stylesheets."""
    review=assembly['privateReview'];pilot=assembly.get('localStaticPilot',{})
    kinds={'base':review.get('assetDecodeAudit',{}).get('derivedKinds',{}),'extended':pilot.get('derivedKinds',{})}
    if 'retainedOfficialStyles' not in assembly:
        assert not any(row.get('retained-official-template-css',0) for row in kinds.values())
        return
    styles=assembly['retainedOfficialStyles']
    assert styles['version']==1 and styles['status']=='verified-retained-official-template-styles'
    assert styles['sourceCapturesChanged'] is False and styles['htmlTextChanged'] is False
    assert styles['historicalPixelIdentityAtPageCaptureEstablished'] is False
    assert re.fullmatch(r'[0-9a-f]{64}',styles['presentationModuleSha256'])
    for mode in ('base','extended'):
        summary=styles[mode];counts=kinds[mode]
        assert summary['baselineVariant']==mode
        assert summary['baselineAssemblySha256']==assembly['baselineVerification'][mode]['assemblySha256']
        assert summary['sourceCapturesChanged'] is False and summary['htmlTextChanged'] is False
        assert all(type(summary[k]) is int and summary[k]>=0 for k in ('pages','derivedCssAssets','localizedDependencyAssets'))
        assert 0<summary['pages']<=review['officialHtmlTotal']
        assert summary['derivedCssAssets']==counts.get('retained-official-template-css',0)>0
        assert summary['localizedDependencyAssets']<=counts.get('localized-image',0)
        assembly_sha=assembly['privateArchiveSha256'] if mode=='base' else pilot['assemblySha256']
        review_sha=review['navigation']['archiveSha256'] if mode=='base' else pilot['reviewSha256']
        assert styles['assetAuditBindings'][mode]=={'assemblySha256':assembly_sha,'reviewSha256':review_sha,'officialStyleBaselineAssemblySha256':summary['baselineAssemblySha256']}
    assert review['assetDecodeAudit']['officialStyleBaselineAssemblySha256']==styles['base']['baselineAssemblySha256']
    control=styles['controlTextPreservation']
    assert control==assembly['derivedMediaPresentation']['controlTextPreservation']
    assert control['version']==3 and control['officialStyleBaselineAssemblySha256']==styles['extended']['baselineAssemblySha256']
    assert control['retainedStylePagesReproduced']==styles['extended']['pages']
    assert control['retainedStyleAssetsVerified']==styles['extended']['derivedCssAssets']
    assert control['finalReviewSha256']==pilot['reviewSha256']
    assert control['allOrderedTextAndTextAttributesPreserved'] is True and control['allOtherHtmlBytesPreserved'] is True

def check_derived_header_presentation(assembly):
    """Keep original rendered frames and translated header images distinct."""
    late_headers=check_derived_header_2020(assembly)
    review=assembly['privateReview'];asset=review.get('assetDecodeAudit',{})
    pilot=assembly.get('localStaticPilot',{})
    kinds={'base':asset.get('derivedKinds',{}),'extended':pilot.get('derivedKinds',{})}
    header_kinds={'static-rendered-frame','localized-header-image'}
    if 'derivedPresentation' not in assembly:
        assert not any(header_kinds.intersection(counts) for counts in kinds.values())
        assert 'derivedHeaderLocalization' not in assembly
        return
    derived=assembly['derivedPresentation']
    assert type(derived['version']) is int and derived['version'] in (1,2)
    assert type(derived['derivedImages']) is int and derived['derivedImages']>0
    assert derived['packages']==[r for r in assembly['directSourceRetention']['packages'] if r['kind']=='static-flash-presentation']
    counts_by_mode={mode:{kind:count for kind,count in kinds[mode].items() if kind in header_kinds} for mode in kinds}
    if late_headers:
        for counts in counts_by_mode.values():
            assert counts.get('localized-header-image',0)>late_headers
            counts['localized-header-image']-=late_headers
    if derived['version']==1:
        assert derived['status']=='static-derived-presentation-only'
        assert not any(counts.get('localized-header-image',0) for counts in kinds.values())
        assert derived['derivedImages']==kinds['base'].get('static-rendered-frame',asset['derivedImages'])
        assert derived['derivedImages']==kinds['extended'].get('static-rendered-frame',pilot['derivedImages'])
    else:
        assert derived['status']=='verified-header-presentation-only'
        assert derived['derivedKinds']==counts_by_mode
        assert all(counts and sum(counts.values())==derived['derivedImages'] for counts in counts_by_mode.values())
        assert all(type(count) is int and count>0 for counts in counts_by_mode.values() for count in counts.values())
    for mode in ('base','extended'):
        presentation=derived[mode]
        counts=counts_by_mode[mode]
        expected_kind=('mixed-static-and-localized-headers' if counts.get('static-rendered-frame',0) else 'localized-header-image') if counts.get('localized-header-image',0) else 'static-rendered-frame'
        assert presentation['kind']==expected_kind
        assert presentation['bundleSha256'] in {r['sourceSha256'] for r in derived['packages']}
        assert type(presentation['pages']) is int and 0<presentation['pages']<=review['officialHtmlTotal']
        assert all(type(presentation[k]) is int and presentation[k]>=0 for k in ('addedRussianLabels','unavailableLinks'))
    assert derived['note']
    localized=any(counts.get('localized-header-image',0) for counts in kinds.values())
    if not localized:
        assert 'derivedHeaderLocalization' not in assembly
        return
    assert derived['version']==2 and 'derivedHeaderLocalization' in assembly
    headers=assembly['derivedHeaderLocalization']
    assert headers['version']==1 and headers['status']=='verified-separate-russian-header-presentation'
    source_sha=headers['sourceBundleSha256'];original_sha=headers['sourceHeaderBundleSha256']
    assert all(re.fullmatch(r'[0-9a-f]{64}',value) for value in (source_sha,original_sha,headers['presentationModuleSha256']))
    retained=assembly['directSourceRetention']
    packages=[row for row in retained['packages'] if row['kind']=='localized-official-header-presentation']
    assert retained['localizedHeaderPresentationPackages']==len(packages)==1+late_headers
    matching=[row for row in packages if row['sourceSha256']==source_sha]
    assert len(matching)==1 and headers['retainedPackage']==matching[0]
    assert matching[0]['manifest']=='raw-wayback-dump/direct-sources/source-'+source_sha+'/manifest.json'
    assert headers['historicalTextChanged'] is False and headers['sourceHeaderFramesPreservedInBundle'] is True
    assert type(headers['reviewedImages']) is int and headers['reviewedImages']>0
    assert isinstance(headers['pixelChecks'],dict) and len(headers['pixelChecks'])==headers['reviewedImages']
    for identifier,pixels in headers['pixelChecks'].items():
        assert isinstance(identifier,str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,63}',identifier)
        required={'maskedPixels','outsidePixels','changedTextPixels','outsideChangedPixels','outsideAlphaChangedPixels'}
        assert set(pixels) in (required,required|{'insideAlphaChangedPixels'})
        assert all(type(count) is int and count>=0 for count in pixels.values())
        assert 0<pixels['changedTextPixels']<=pixels['maskedPixels']
        assert pixels['outsideChangedPixels']==pixels['outsideAlphaChangedPixels']==0
        if 'insideAlphaChangedPixels' in pixels:assert pixels['insideAlphaChangedPixels']<=pixels['changedTextPixels']
    assert headers['derivedKinds']==counts_by_mode
    assert asset['officialHeaderLocalizationBundleSha256']==source_sha
    for mode in ('base','extended'):
        presentation=derived[mode];counts=counts_by_mode[mode]
        assert presentation['bundleSha256']==original_sha
        assert presentation['localizationBundleSha256']==source_sha
        assert presentation['reviewedLocalizedImages']==headers['reviewedImages']
        assert counts.get('localized-header-image',0)<=headers['reviewedImages']
        assert type(presentation['localizedPages']) is int and 0<=presentation['localizedPages']<=presentation['pages']
        assert (presentation['localizedPages']>0)==bool(counts.get('localized-header-image',0))
        if presentation['kind']=='localized-header-image':assert presentation['localizedPages']==presentation['pages']
        if presentation['kind']=='mixed-static-and-localized-headers':assert presentation['localizedPages']<presentation['pages']
        assembly_sha=assembly['privateArchiveSha256'] if mode=='base' else pilot['assemblySha256']
        review_sha=review['navigation']['archiveSha256'] if mode=='base' else pilot['reviewSha256']
        assert headers['assetAuditBindings'][mode]=={'assemblySha256':assembly_sha,'reviewSha256':review_sha,'officialHeaderLocalizationBundleSha256':source_sha}
    control=headers['controlTextPreservation']
    assert control==assembly['derivedMediaPresentation']['controlTextPreservation']
    assert control['officialHeaderLocalizationBundleSha256']==source_sha
    assert control['finalReviewSha256']==pilot['reviewSha256']
    assert control['html']==assembly['formats']['html'] and control['originalEditorialNodes']==review['nodes']
    assert control['allOrderedTextAndTextAttributesPreserved'] is True and control['allOtherHtmlBytesPreserved'] is True
    assert headers['note']
if 'derivedPresentation' in assembly:
    check_derived_header_presentation(assembly)
if 'derivedMediaPresentation' in assembly:
    media=assembly['derivedMediaPresentation']
    assert media['version']==1 and media['status']=='static-archived-media-presentation-only'
    assert media['sourceBundleSha256'] in {r['sourceSha256'] for r in assembly['directSourceRetention']['packages'] if r['kind']=='static-flash-presentation'}
    for mode in ('base','extended'):
        presentation=media[mode]
        assert presentation['kind']=='static-html-from-archived-data'
        assert presentation['bundleSha256']==media['sourceBundleSha256']
        assert all(type(presentation[k]) is int and presentation[k]>=0 for k in ('backgroundPages','carouselNotices','addedRussianLabels','retainedCarouselArtwork'))
        assert presentation['backgroundPages']<=review['officialHtmlTotal'] and presentation['carouselNotices']<=review['officialHtmlTotal']
        assert presentation['addedRussianLabels']==presentation['backgroundPages']+presentation['carouselNotices']
        assert presentation['retainedCarouselArtwork']==0
        proof=media['byteSurgeryProof'][mode]
        assert proof['reviewSha256']==(review['navigation']['archiveSha256'] if mode=='base' else assembly['localStaticPilot']['reviewSha256'])
        assert proof['byteIdenticalReinsertion'] is True
        assert all(proof[k]==presentation[k] for k in ('backgroundPages','carouselNotices','addedRussianLabels'))
        assert max(presentation['backgroundPages'],presentation['carouselNotices'])<=proof['verifiedMediaPages']<=presentation['addedRussianLabels']
    assert all(review['navigation'][k]==0 for k in ('derivedFragmentLinks','derivedFragmentTargets','missingDerivedFragments'))
    assert media['note']
def check_derived_image_localization(assembly):
    """Bind public presentation counts to the retained image and audit evidence."""
    check_derived_header_presentation(assembly)
    check_retained_official_styles(assembly)
    review=assembly['privateReview'];pilot=assembly.get('localStaticPilot',{})
    asset=review.get('assetDecodeAudit',{})
    kinds={'base':asset.get('derivedKinds',{}),'extended':pilot.get('derivedKinds',{})}
    localized_kinds={'localized-image','editorial-ad-placeholder','localized-official-css'}
    if 'derivedImageLocalization' not in assembly:
        # Published releases before image localization remain valid, but new
        # derivative counts cannot omit their source/preservation evidence.
        assert not any(localized_kinds.intersection(row) for row in kinds.values())
        return
    images=assembly['derivedImageLocalization']
    assert images['version']==1 and images['status']=='verified-separate-russian-image-presentation'
    source_sha=images['sourceBundleSha256']
    assert re.fullmatch(r'[0-9a-f]{64}',source_sha)
    assert re.fullmatch(r'[0-9a-f]{64}',images['presentationModuleSha256'])
    retained=assembly['directSourceRetention']
    packages=[row for row in retained['packages'] if row['kind']=='localized-official-image-presentation']
    assert retained['localizedImagePresentationPackages']==len(packages)==1
    assert images['retainedPackage']==packages[0] and packages[0]['sourceSha256']==source_sha
    assert packages[0]['manifest']=='raw-wayback-dump/direct-sources/source-'+source_sha+'/manifest.json'
    assert images['htmlTextChanged'] is False
    assert type(images['reviewedImages']) is int and images['reviewedImages']>0
    assert isinstance(images['pixelChecks'],dict) and len(images['pixelChecks'])==images['reviewedImages']
    for identifier,pixels in images['pixelChecks'].items():
        assert isinstance(identifier,str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,63}',identifier)
        required={'maskedPixels','outsidePixels','changedTextPixels','outsideChangedPixels','outsideAlphaChangedPixels'}
        assert set(pixels) in (required,required|{'insideAlphaChangedPixels'})
        assert all(type(count) is int and count>=0 for count in pixels.values())
        assert 0<pixels['changedTextPixels']<=pixels['maskedPixels']
        assert pixels['outsideChangedPixels']==pixels['outsideAlphaChangedPixels']==0
        if 'insideAlphaChangedPixels' in pixels:
            # Transparent lettering needs new glyph alpha inside the reviewed
            # text mask; the exact-bundle audit still forbids outside changes.
            assert pixels['insideAlphaChangedPixels']<=pixels['changedTextPixels']
    assert images['derivedKinds']==kinds and all(kinds.values())
    assert images['originalAssetsPreserved']==assembly['originalAssetPreservation']
    header=assembly['derivedPresentation']
    assert type(header['derivedImages']) is int and header['derivedImages']>0
    for mode in ('base','extended'):
        summary=images[mode];counts=kinds[mode]
        assert set(counts)<={'static-rendered-frame','localized-header-image','retained-official-template-css',*localized_kinds}
        assert all(type(count) is int and count>0 for count in counts.values())
        late_headers=1 if 'derivedHeader2020' in assembly else 0
        assert counts.get('static-rendered-frame',0)+counts.get('localized-header-image',0)==header['derivedImages']+late_headers
        assert summary['kind']=='localized-official-images' and summary['bundleSha256']==source_sha
        assert summary['reviewedImages']==images['reviewedImages'] and summary['htmlTextChanged'] is False
        for field in ('pages','rewrittenReferences','localizedImages','derivedCss','advertisingPlaceholders'):
            assert type(summary[field]) is int and summary[field]>=0
        assert summary['pages']<=review['officialHtmlTotal'] and summary['rewrittenReferences']>=summary['pages']
        assert summary['localizedImages']==counts.get('localized-image',0)<=images['reviewedImages']
        assert summary['derivedCss']==counts.get('localized-official-css',0)
        assert summary['advertisingPlaceholders']==counts.get('editorial-ad-placeholder',0)<=1
        if mode=='base':
            assembly_sha=assembly['privateArchiveSha256'];review_sha=review['navigation']['archiveSha256']
            derived_images=asset['derivedImages'];derived_css=asset['derivedCss']
            assert asset['assemblySha256']==assembly_sha and asset['reviewSha256']==review_sha
            assert asset['officialImagesBundleSha256']==source_sha
            assert asset['derivedAssets']==sum(counts.values())
        else:
            assembly_sha=pilot['assemblySha256'];review_sha=pilot['reviewSha256']
            derived_images=pilot['derivedImages'];derived_css=pilot['derivedCss']
        assert derived_css==summary['derivedCss']+counts.get('retained-official-template-css',0)
        assert derived_images==header['derivedImages']+late_headers+summary['localizedImages']+summary['advertisingPlaceholders']
        binding=images['assetAuditBindings'][mode]
        assert binding=={'assemblySha256':assembly_sha,'reviewSha256':review_sha,'officialImagesBundleSha256':source_sha}
        original=images['originalAssetsPreserved'][mode]
        assert type(original['version']) is int and original['version'] in (1,2)
        assert original['assemblySha256']==assembly_sha and original['reviewSha256']==review_sha
        assert original['previousAssemblySha256']==assembly['sourcePreservation'][mode]['previousAssemblySha256']
        assert re.fullmatch(r'[0-9a-f]{64}',original['previousReviewSha256'])
        if original['version']==1:
            assert original['allPriorRawCaptureBytesAndIdentitiesPreserved'] is True
        else:
            source=assembly['sourcePreservation'][mode]
            assert source['version']==2
            assert original['status']=='verified-original-assets-with-explicit-later-css-captures'
            assert original['sourceBundleSha256']==source['sourceBundleSha256']
            assert original['allPriorSourcePackagesByteIdentical'] is True and original['allPriorRawCaptureBytesVerified'] is True
            assert original['allCurrentOriginalAssetBytesMatchAssembly'] is True
            assert type(original['replacedOriginalCssFiles']) is int and original['replacedOriginalCssFiles']==source['replacedFormats'].get('css',0)
            expected_assets=asset['assets'] if mode=='base' else pilot['decodedAssets']
            assert type(original['currentOriginalAssetFiles']) is int and original['currentOriginalAssetFiles']==expected_assets
        assert original['originalNonCssAssetBytesUnchanged'] is True
        for field in ('previousRawCaptures','originalImageFilesPreserved','originalFontFilesPreserved','originalCssFilesPreserved',
                      'originalAssetPathsPreserved','cssFilesWithReferenceOnlyChanges','byteIdenticalAssetBytes'):
            assert type(original[field]) is int and original[field]>=0
        assert original['previousRawCaptures']==assembly['sourcePreservation'][mode]['previousSelectedCaptures']>0
        assert original['originalAssetPathsPreserved']==sum(original[key] for key in ('originalImageFilesPreserved','originalFontFilesPreserved','originalCssFilesPreserved'))+original.get('replacedOriginalCssFiles',0)
        assert original['cssFilesWithReferenceOnlyChanges']<=original['originalCssFilesPreserved']
        assert original['byteIdenticalAssetBytes']>0 and original['note']
    control=images['controlTextPreservation']
    assert control==assembly['derivedMediaPresentation']['controlTextPreservation']
    assert control['version']==(3 if 'derivedHeader2020' in assembly or 'retainedOfficialStyles' in assembly else 2) and control['status']=='verified-original-and-header-text-preserved'
    assert re.fullmatch(r'[0-9a-f]{64}',control['controlReviewSha256'])
    assert control['finalReviewSha256']==pilot['reviewSha256'] and control['officialImagesBundleSha256']==source_sha
    assert control['html']==assembly['formats']['html'] and control['originalEditorialNodes']==review['nodes']
    assert control['derivedHeaderLabelsCompared']==header['extended']['addedRussianLabels']
    assert control['headerPagesWithExactReinsertion']==header['extended']['pages']
    assert control['mediaPagesReversedWithExactReinsertion']==assembly['derivedMediaPresentation']['byteSurgeryProof']['extended']['verifiedMediaPages']
    assert control['localizedImagePageRewritesReproduced']==images['extended']['pages']
    assert control['allOrderedTextAndTextAttributesPreserved'] is True and control['allOtherHtmlBytesPreserved'] is True
    assert images['note'] and control['scope']
def check_source_edition_partitions(assembly):
    """Verify the explicit partition between retained, replaced and added pages."""
    proofs=assembly.get('sourcePreservation',{})
    if not any(row.get('version')==2 for row in proofs.values()):return
    assert set(proofs)=={'base','extended'}
    baseline=assembly['baselineVerification'];review=assembly['privateReview'];pilot=assembly['localStaticPilot']
    delta=assembly['editorialDelta'];retained=assembly['editorialRetention']
    assert delta['version']==2
    assert delta['previousAppliedNodes']==baseline['nodes'] and delta['appliedNodes']==review['nodes']
    assert retained['version']==3 and retained['status']=='verified-ciphertext-and-manifest-retained'
    assert retained['commit']==assembly['directSourceRetention']['commit']
    for mode in ('base','extended'):
        source=proofs[mode]
        assert source['version']==2 and source['status']=='verified-explicit-later-official-source-selection'
        assert source['sourceScope']=='pandorasaga.com/'
        assert re.fullmatch(r'[0-9a-f]{64}',source['sourceBundleSha256'])
        assert source['sourceRun']=='local-'+source['sourceBundleSha256']
        assert source['sourceBundleSha256'] in {row['sha256'] for row in assembly['directSources']}
        assert source['previousAssemblySha256']==baseline[mode]['assemblySha256']
        assert source['assemblySha256']==(assembly['privateArchiveSha256'] if mode=='base' else pilot['assemblySha256'])
        numeric=('reviewedSourceRecords','previousOrderedInputCount','orderedInputCount','previousAlternateRecords','alternateRecords',
                 'additionalAlternateRecordsBeyondReplacements','previousSelectedCaptures','selectedCaptures','unchangedSelectedCaptures',
                 'addedSelectedCaptures','replacedCaptures','newUniqueHtmlPayloads','addedPreviouslyCapturedHtmlPayloadRecords',
                 'previousRawBytesChecked','rawBytesChecked')
        assert all(type(source[k]) is int and source[k]>=0 for k in numeric)
        assert source['orderedInputCount']==source['previousOrderedInputCount']+1
        assert source['previousInputRelativeOrderPreserved'] is True and source['previousInputPrefixPreserved'] is False
        assert source['allPriorSourcePackagesByteIdentical'] is True and source['allPriorRawCaptureBytesVerified'] is True
        assert source['priorAlternateCapturesPreserved'] is True
        assert source['allPriorCapturesRemainSelected'] is (source['replacedCaptures']==0)
        assert source['previousSelectedCaptures']==source['unchangedSelectedCaptures']+source['replacedCaptures']
        assert source['selectedCaptures']==source['previousSelectedCaptures']+source['addedSelectedCaptures']
        assert source['alternateRecords']==source['previousAlternateRecords']+source['replacedCaptures']+source['additionalAlternateRecordsBeyondReplacements']
        assert re.fullmatch(r'[0-9a-f]{64}',source['sourceInputInventorySha256'])
        for field,total in (('reviewedSourceFormats','reviewedSourceRecords'),('addedFormats','addedSelectedCaptures'),('replacedFormats','replacedCaptures')):
            assert isinstance(source[field],dict) and set(source[field])<={'html','image','css','font','script','svg-inert'}
            assert all(type(count) is int and count>0 for count in source[field].values())
            assert sum(source[field].values())==source[total]
        html=source['html']
        assert set(html)=={'previous','current','unchanged','replaced','added','removed'}
        assert all(type(count) is int and count>=0 for count in html.values())
        assert html['removed']==0 and html['previous']==baseline['html']
        assert html['current']==assembly['formats']['html']==review['appliedHtml']
        assert html['previous']==html['unchanged']+html['replaced']
        assert html['current']==html['previous']+html['added']
        assert html['added']==source['addedFormats'].get('html',0) and html['replaced']==source['replacedFormats'].get('html',0)
        assert source['newUniqueHtmlPayloads']+source['addedPreviouslyCapturedHtmlPayloadRecords']<=html['added']
        text=delta['textPreservation'][mode]
        assert text['version']==2 and text['status']=='verified-explicit-source-edition-text-partition'
        assert text['sourceBundleSha256']==source['sourceBundleSha256']
        assert text['previousReviewSha256']==baseline[mode]['reviewSha256']
        assert re.fullmatch(r'[0-9a-f]{64}',text['controlReviewSha256'])
        assert text['verifiedExistingHtml']==html['previous'] and text['unchangedExistingHtml']==text['preservedPriorTextHtml']==html['unchanged']
        assert text['replacedExistingHtml']==text['changedExistingHtml']==html['replaced'] and text['newHtml']==html['added']
        assert text['removedHtml']==text['correctedExistingHtml']==text['correctedExistingNodes']==0
        assert text['allPriorTranslatedBodiesUnchanged'] is (html['replaced']==0)
        for field in ('unchangedExistingNodes','previousReplacedNodes','replacementNodes','newNodes','newAdditionalTextNodes',
                      'replacementAdditionalTextNodes','previousReplacedAdditionalTextNodes','newAdditionalAttributeNodes',
                      'replacementAdditionalAttributeNodes','previousReplacedAdditionalAttributeNodes'):
            assert type(text[field]) is int and text[field]>=0
        assert text['unchangedExistingNodes']+text['previousReplacedNodes']==baseline['nodes']
        assert text['unchangedExistingNodes']+text['replacementNodes']+text['newNodes']==review['nodes']
        assert type(text['netNodeDelta']) is int and text['netNodeDelta']==review['nodes']-baseline['nodes']
        assert text['newHtml']+text['replacedExistingHtml']==retained['newHtml']==delta['newSourceEditionHtml']
        assert text['newNodes']+text['replacementNodes']==retained['newNodes']==delta['newSourceEditionNodes']
        assert text['newAdditionalTextNodes']+text['replacementAdditionalTextNodes']==retained['newAdditionalTextNodes']
        assert text['newAdditionalAttributeNodes']+text['replacementAdditionalAttributeNodes']==retained['newAdditionalAttributeNodes']
        assert delta['newlyTranslatedHtml']==text['newHtml'] and delta['replacedSourceHtml']==text['replacedExistingHtml']
        assert delta['newlyTranslatedNodes']==text['newNodes'] and delta['replacementNodes']==text['replacementNodes']
        assert delta['previousReplacedNodes']==text['previousReplacedNodes']
    integer_fields=('newHtml','newNodes','newAdditionalTextNodes','newAdditionalAttributeNodes','newRetainedIdentifierNodes',
        'verifiedAdditionalTextNodes','verifiedAdditionalAttributeNodes','retainedJapaneseNameNodes','retainedPageVersions',
        'selectedEditorialPages','unselectedRetainedPageVersions','selectedEditorialPacketNodes','selectedAdditionalTextNodes',
        'unselectedAdditionalTextNodes','selectedAdditionalAttributeNodes','unselectedAdditionalAttributeNodes',
        'unchangedPriorBundles','verifiedBundles','matchingCiphertextAndManifestFiles','newCloudBundles','newDirectBundles')
    assert all(type(retained[k]) is int and retained[k]>=0 for k in integer_fields)
    assert retained['matchingCiphertextAndManifestFiles']==2*retained['verifiedBundles']
    assert retained['verifiedBundles']==review['verifiedEditorialBundles']==retained['unchangedPriorBundles']+len(retained['newBundles'])
    assert retained['revisedBundles']==[]
    assert retained['newCloudBundles']+retained['newDirectBundles']==len(retained['newBundles'])
    assert retained['retainedPageVersions']==review['verifiedEditorialPages']==retained['selectedEditorialPages']+retained['unselectedRetainedPageVersions']
    assert retained['selectedEditorialPages']==review['selectedEditorialPages']<=review['appliedHtml']
    assert 0<review['selectedEditorialNodes']<=review['nodes'] and retained['selectedEditorialPacketNodes']<=review['verifiedEditorialNodes']
    for kind in ('Text','Attribute'):
        assert retained['verifiedAdditional'+kind+'Nodes']==retained['selectedAdditional'+kind+'Nodes']+retained['unselectedAdditional'+kind+'Nodes']
        assert retained['selectedAdditional'+kind+'Nodes']==review['additional'+kind+'Nodes']
    assert retained['newRetainedIdentifierNodes']<=retained['retainedJapaneseNameNodes']<=review['verifiedEditorialNodes']
    assert delta['newSourceAdditionalAttributeNodes']==retained['newAdditionalAttributeNodes']
    assert delta['newSourceRetainedIdentifierNodes']==retained['newRetainedIdentifierNodes']

check_source_edition_partitions(assembly)
check_derived_image_localization(assembly)
assert 0<review['verifiedEditorialBundles']<=review['verifiedEditorialPages']<=review['appliedHtml']
if 'reviewedPrunedHtml' in review:
    assert type(review['reviewedPrunedHtml']) is int and 0<=review['reviewedPrunedHtml']<=review['appliedHtml']
    assert type(review['reviewedPrunedNodes']) is int and review['reviewedPrunedNodes']>=review['reviewedPrunedHtml']
    assert review['reviewedPrunedNodes']<=review['verifiedEditorialNodes']
assert 0<review['verifiedEditorialNodes']<=review['nodes']
assert review['verifiedEditorialPages']==sum(g['html'] for g in groups if g['report'].startswith('raw-wayback-dump/editorial/'))
assert review['verifiedEditorialNodes']==sum(g['nodes'] for g in groups if g['report'].startswith('raw-wayback-dump/editorial/'))
visual=assembly['visualRecovery']
priority=json.loads((Path(__file__).resolve().parents[1]/'data/official-visual-priorities.json').read_text(encoding='utf-8'))
assert priority['sourceRunId']==visual['sourceRunId']==assembly['sourceRunIds'][-1]
assert priority['assemblySha256']==assembly['privateArchiveSha256']
assert 0<=visual['officialHtmlWithRestoredMainCss']<=visual['officialHtmlChecked']<=assembly['formats']['html']
assert priority['officialHtmlChecked']==visual['officialHtmlChecked']
assert len(priority['rows'])==visual['eligiblePriorityUrls']==len({r['url'] for r in priority['rows']})
if 'basePriorityUrlsResolvedByLocalSupplement' in visual:
    assert all(type(visual[k]) is int and visual[k]>=0 for k in ('basePriorityUrlsResolvedByLocalSupplement','extendedMissingPriorityUrls'))
    assert visual['basePriorityUrlsResolvedByLocalSupplement']+visual['extendedMissingPriorityUrls']==visual['eligiblePriorityUrls']
    assert visual['extendedInventoryAssemblySha256']==assembly['localStaticPilot']['assemblySha256']
assert sum(r['cssDependentPages']>0 for r in priority['rows'])==visual['priorityUrlsThroughCss']
assert all(5<=r['referenceCount']<=visual['officialHtmlChecked'] and max(r['directPages'],r['cssDependentPages'])<=r['referenceCount']<=r['directPages']+r['cssDependentPages'] for r in priority['rows'])
assert priority['version'] in (1,2)
if priority['version']==2:
    assert all(0<=r['selectorMatchedPages']<=r['cssDependentPages'] and 0<=r['cssUncertainPages']<=r['cssDependentPages'] and
               max(r['directPages'],r['selectorMatchedPages'],r['cssUncertainPages'])<=r['priorityReferenceCount']<=min(r['referenceCount'],r['directPages']+r['selectorMatchedPages']+r['cssUncertainPages']) for r in priority['rows'])
    assert visual['extraPriorityUrls']==sum(r['priorityReferenceCount']>=5 for r in priority['rows'])
    assert visual['reducedDependencyWeights']==sum(r['priorityReferenceCount']<r['referenceCount'] for r in priority['rows'])
nav_priority=json.loads((Path(__file__).resolve().parents[1]/'data/official-navigation-priorities.json').read_text(encoding='utf-8'))
assert nav_priority['version']==1 and nav_priority['sourceRunId'] in assembly['sourceRunIds']
assert len(nav_priority['assemblySha256'])==64
if nav_priority['sourceRunId']==assembly['sourceRunIds'][-1]:
    assert nav_priority['assemblySha256']==assembly['privateArchiveSha256']
    assert nav_priority['officialHtmlChecked']==visual['officialHtmlChecked']
assert len(nav_priority['rows'])==len({r['url'] for r in nav_priority['rows']})
assert all(5<=r['referenceCount']<=nav_priority['officialHtmlChecked'] for r in nav_priority['rows'])
fan_priority=json.loads((Path(__file__).resolve().parents[1]/'data/fan-visual-priorities.json').read_text(encoding='utf-8'))
assert fan_priority['version'] in (1,2) and fan_priority['sourceRunId'] in assembly['sourceRunIds']
assert len(fan_priority['assemblySha256'])==64
if fan_priority['sourceRunId']==assembly['sourceRunIds'][-1]:
    assert fan_priority['assemblySha256']==assembly['privateArchiveSha256']
    assert fan_priority['nonOfficialHtmlChecked']==assembly['formats']['html']-review['officialHtmlTotal']
assert 0<=fan_priority['nonOfficialScopesChecked']<=assembly['scopes']
assert len(fan_priority['rows'])==len({(r['scope'],r['url']) for r in fan_priority['rows']})
assert all(r['scope']!='pandorasaga.com/' and 2<=r['referenceCount']<=fan_priority['nonOfficialHtmlChecked'] and max(r['directPages'],r['cssDependentPages'])<=r['referenceCount']<=r['directPages']+r['cssDependentPages'] for r in fan_priority['rows'])
if fan_priority['version']==2:
    assert all(type(r['priorityReferenceCount']) is int and r['priorityReferenceCount'] in (0,r['referenceCount']) and (r['priorityReferenceCount'] or r['cssDependentPages']==0) for r in fan_priority['rows'])
fan_effective=sum(r.get('priorityReferenceCount',r['referenceCount'])>=2 for r in fan_priority['rows'])
assert progress['fanVisualPriorities']['eligibleResources']==len(fan_priority['rows'])
assert progress['fanVisualPriorities']['priorityResources']==fan_effective
assert progress['fanVisualPriorities']['headIconOnlyResources']==len(fan_priority['rows'])-fan_effective
fan_nav_priority=json.loads((Path(__file__).resolve().parents[1]/'data/fan-navigation-priorities.json').read_text(encoding='utf-8'))
assert fan_nav_priority['version'] in (1,2) and fan_nav_priority['sourceRunId'] in assembly['sourceRunIds']
assert len(fan_nav_priority['assemblySha256'])==64
if fan_nav_priority['sourceRunId']==assembly['sourceRunIds'][-1]:
    assert fan_nav_priority['assemblySha256']==assembly['privateArchiveSha256']
    assert fan_nav_priority['nonOfficialHtmlChecked']==assembly['formats']['html']-review['officialHtmlTotal']
assert 0<=fan_nav_priority['nonOfficialScopesChecked']<=assembly['scopes']
assert len(fan_nav_priority['rows'])==len({(r['scope'],r['url']) for r in fan_nav_priority['rows']})
from cloud_wayback import fan_navigation_eligible
assert all(2<=r['referenceCount']<=fan_nav_priority['nonOfficialHtmlChecked'] and fan_navigation_eligible({**r,'kind':'page','status':'pending'},set()) for r in fan_nav_priority['rows'])
coverage_rows=fan_nav_priority['coverageRows'] if fan_nav_priority['version']==2 else []
coverage_identities={(r['scope'],r['url']) for r in coverage_rows}
assert len(coverage_rows)==len(coverage_identities)
assert not coverage_identities & {(r['scope'],r['url']) for r in fan_nav_priority['rows']}
assert all(set(r)=={'scope','url','referenceCount','sourcePageCount'} and type(r['referenceCount']) is int and r['referenceCount']==1 and type(r['sourcePageCount']) is int and r['sourcePageCount']==1 and fan_navigation_eligible({**r,'kind':'page','status':'pending'},set()) for r in coverage_rows)
coverage_scopes=Counter(r['scope'] for r in coverage_rows)
assert all(1<=n<=2 for n in coverage_scopes.values())
assert len(coverage_scopes)<=fan_nav_priority['nonOfficialScopesChecked']
assert progress['fanNavigationPriorities']['eligibleCoveragePageTargets']==len(coverage_rows)
assert progress['fanNavigationPriorities']['eligibleCoverageScopes']==len(coverage_scopes)
assert 'Объединение уже полученных исходников' in (root/'cloud-progress.html').read_text(encoding='utf-8')
assert 'cloud-progress.html' in (root/'queue.html').read_text(encoding='utf-8')
if progress['cloud'] is not None:
    cp=progress['cloud'];assert sum(cp['statusCounts'].values())==cp['queue']
    assert cp['reportMatchMode'] in ('missing','mismatch','legacy-counts-only','sha256')
    assert cp['reportMatchesCheckpoint']==(cp['reportMatchMode']=='sha256')
    if cp['reportMatchMode'] in ('missing','mismatch'):assert cp['runId'] is None
    assert sum(cp['acceptedFormats'].values())==cp['statusCounts'].get('accepted',0)
    inv=cp['inventory']
    assert set(inv['distinctRecordedPayloadsByFormat'])<=set(cp['acceptedFormats'])
    assert set(inv['acceptedWithoutValidHashByFormat'])<=set(cp['acceptedFormats'])
    assert set(inv['retainedOutsideAssemblyByFormat'])<=set(cp['acceptedFormats'])
    for fmt,count in cp['acceptedFormats'].items():
        assert inv['distinctRecordedPayloadsByFormat'].get(fmt,0)+inv['acceptedWithoutValidHashByFormat'].get(fmt,0)<=count
        assert inv['retainedOutsideAssemblyByFormat'].get(fmt,0)<=count
    outside=sum(inv['retainedOutsideAssemblyByFormat'].values())
    assert 0<=inv['retainedOutsideAssemblyRunCount']<=outside
    assert 0<=outside+inv['retainedWithoutValidRun']<=cp['retained']
    assert cp['pendingHtml']+cp['pendingAssets']==cp['statusCounts'].get('pending',0)
    assert sum(cp['pendingAssetLanes'].values())==cp['pendingAssets']
    assert set(cp['pendingAssetLanes']) <= {'layout','image','inert-or-unknown'}
    assert cp['retryWithScheduledTime']<=cp['statusCounts'].get('retry',0)
    assert 0<=cp['navigationPrioritized']<=cp['statusCounts'].get('pending',0)+cp['statusCounts'].get('retry',0)
    assert 0<=cp['fanVisualPrioritized']<=cp['statusCounts'].get('pending',0)+cp['statusCounts'].get('retry',0)
    assert 0<=cp['fanNavigationPrioritized']<=cp['statusCounts'].get('pending',0)+cp['statusCounts'].get('retry',0)
    assert 0<=cp['fanNavigationCoverageScopes']<=cp['fanNavigationCoveragePrioritized']<=2*cp['fanNavigationCoverageScopes']
    assert cp['fanNavigationCoveragePrioritized']<=cp['statusCounts'].get('pending',0)+cp['statusCounts'].get('retry',0)
    if 'lastFanNavigationCoverageAttempts' in cp or 'lastFanNavigationCoverageAttemptedScopes' in cp:
        assert cp['reportMatchesCheckpoint']
        assert type(cp['lastFanNavigationCoverageAttempts']) is int and type(cp['lastFanNavigationCoverageAttemptedScopes']) is int
        assert 0<=cp['lastFanNavigationCoverageAttempts']==cp['lastFanNavigationCoverageAttemptedScopes']<=2

# Verify source facts and exact honor terminology without promoting to a full mirror.
honor=json.loads((root/'portal-preview/honor-tables.json').read_text(encoding='utf-8'))
assert honor['sourceId']=='379' and honor['stamp']=='20101128041743'
assert [len(x['rows']) for x in honor['blocks']]==[12,10,13,3,3,6]
assert sum(r[2]=='Не раскрыто' for r in honor['blocks'][1]['rows'])==3
assert honor['blocks'][0]['rows'][7][2:4]==['129 000','640 000']
assert honor['blocks'][2]['rows'][5][2]=='Физический урон оружием +15'
assert 'honor.html' in (root/'portal-preview/wars.html').read_text(encoding='utf-8')
assert '379' not in ready

assert '25–26.04.2009' in (root/'portal-preview/news.html').read_text(encoding='utf-8')
assert '14.12.2007, 19:00' in (root/'portal-preview/news.html').read_text(encoding='utf-8')
