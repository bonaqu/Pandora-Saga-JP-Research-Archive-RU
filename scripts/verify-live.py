"""Check actual public Pages bytes after deploy; no external translation or source crawling."""
import gzip, hashlib, json, os, sys, time
from pathlib import Path
from publish_reader_release import validate_release,verify_catalog_binding
from publication_manifest import verify_publication
from urllib.request import Request, urlopen
from urllib.parse import urljoin, urlsplit
base=sys.argv[1].rstrip('/')+'/'
assert urlsplit(base).scheme=='https'
expected=os.environ['GITHUB_SHA']
def get_bytes(path,compressed=False):
    headers={'User-Agent':'PandoraArchive-CI/1.0','Cache-Control':'no-cache'}
    if compressed:headers['Accept-Encoding']='gzip'
    with urlopen(Request(urljoin(base,path),headers=headers),timeout=15) as res:
        assert res.status==200
        assert urlsplit(res.url).hostname==urlsplit(base).hostname
        assert urlsplit(res.url).path.startswith(urlsplit(base).path)
        raw=res.read()
        if compressed and res.headers.get('Content-Encoding')=='gzip':
            decoded=gzip.decompress(raw)
            print('Live gzip transport:',path.split('?')[0],len(raw),'encoded /',len(decoded),'decoded')
            return decoded
        return raw
def get(path):
    return get_bytes(path).decode('utf-8')
for attempt in range(6):
    try:
        release=json.loads(get('release.json?commit='+expected))
        assert release['commit']==expected,release
        publication=verify_publication(lambda p:get_bytes(p+'?commit='+expected),release)
        print('Live publication hashes verified:',publication['localizedPages'],len(publication['files']))
        home=get('index.html')
        for entry in json.loads(get('localization-index.json'))['pages']:
            wrapper=get('localized/'+entry['sourceId']+'.html')
            content=get('local-content/'+entry['file'])
            assert 'iframe' in wrapper and 'lang="ru"' in content
        reader=get('private-review.html')
        assert all(x in reader for x in ('private-review-save','private-review-forget','private-review-language','private-review-prev','private-review-next','private-review-bookmark','private-review-bookmark-status'))
        assert 'indexedDB.open' in get('private-review.js')
        assert 'Русские сайты' in home
        assert 'href="private-review.html"' in home and 'href="archive-catalog.html"' in home
        catalog=json.loads(get('archive-catalog.json'))
        assert catalog['status']=='local-archive-catalog-only'
        assert get('archive-catalog.html').count('class="archive-catalog-entry"')==len(catalog['pages'])
        reader=get('private-review.html')
        assert 'id="private-review-file"' in reader and 'sandbox="allow-same-origin"' in reader
        assert 'allow-scripts' not in reader and 'не отправляется на сервер' in reader
        assert 'openReview' in get('private-review.js')
        assert 'id="reader-cloud-key"' in reader and 'reader-cloud.js' in reader
        root=Path(__file__).resolve().parents[1]
        encrypted=validate_release(root/'data'/'reader-release')
        verify_catalog_binding(encrypted,catalog)
        for name in ('reader-cloud.js','private-review.js'):
            script=(root/'site'/name).read_bytes()
            version=hashlib.sha256(script).hexdigest()[:16]
            assert name+'?v='+version in reader
            assert get_bytes(name+'?v='+version)==script
        query='?commit='+expected
        assert get_bytes('reader-cloud.js'+query)==(root/'site'/'reader-cloud.js').read_bytes()
        assert get_bytes('reader-release/manifest.json'+query)==(root/'data'/'reader-release'/'manifest.json').read_bytes()
        from official_release import verify_live as verify_official_live
        verify_official_live(get_bytes,query)
        cipher_hash=hashlib.sha256()
        for part in encrypted['parts']:
            raw=get_bytes('reader-release/'+part['file']+query,compressed=True)
            assert len(raw)==part['bytes'] and hashlib.sha256(raw).hexdigest()==part['sha256']
            cipher_hash.update(raw)
        assert cipher_hash.hexdigest()==encrypted['ciphertextSha256']
        print('Live encrypted review verified:',encrypted['translated'],'/',encrypted['pages'],len(encrypted['parts']),'parts',encrypted['zipSha256'])
        assert 'id="private-prepared-count"' in home
        assert 'Полных локальных страниц об игре:' in home and 'Связанных исторических статей:' in home
        nav=home.split('<nav aria-label="Основная навигация">',1)[1].split('</nav>',1)[0]
        assert 'Исследование' not in nav and 'queue.html' not in nav
        assert 'id="research-tools"' in get('queue.html')
        assert 'МАКЕТ' in get('portal-preview/index.html')
        assert len(json.loads(get('portal-preview/index.json'))['sections'])==7
        assert 'Анализ дополнительных исторических измерений' in get('experiments.html')
        assert len(json.loads(get('measurement-analysis.json'))['series'])==6
        assert len(json.loads(get('historical-fourth-jobs.json'))['rows'])==32
        assert 'Исторические профессии IV ступени' in get('fourth-jobs.html')
        assert 'НЕ отправлены' in get('permission-requests.md')
        audit=json.loads(get('portal-resource-audit.json'))
        assert len(audit['notice']['assets'])==41
        assert 'Проверка ресурсов официального портала' in get('portal-audit.html')
        assert 'Не полный перевод' in get('portal-preview/news/6729.html')
        assert 'Дерево веток умений' in get('portal-preview/beginner.html')
        assert '21:30 / 22:30' in get('portal-preview/news.html')
        honor=json.loads(get('portal-preview/honor-tables.json'))
        assert len(honor['blocks'][2]['rows'])==13
        assert 'Пфальцграф' in get('portal-preview/honor.html')
        assert '25–26.04.2009' in get('portal-preview/news.html')
        progress=json.loads(get('cloud-progress.json'))
        assert progress['publication']['gameArticles']+progress['publication']['relatedArticles']==release['localizedPages']
        assert 'Состояние облачного восстановления' in get('cloud-progress.html')
        print('Live Pages verified:',base,expected,release['localizedPages'])
        break
    except Exception as exc:
        print('Attempt',attempt+1,repr(exc),flush=True)
        if attempt==5: raise
        time.sleep(10)
