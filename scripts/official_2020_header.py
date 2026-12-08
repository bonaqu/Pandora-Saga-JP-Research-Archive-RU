"""Optional, authenticated 900x300 official header for the final portal template.

The legacy 1060x340 bundles remain unchanged. The new bundle retains its exact
inert SWF, renderer proof and generated lettering privately; only a verified PNG
and local HTML navigation enter a review. No historical program runs here.
"""
import io
import json
import posixpath
import re
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin
from zipfile import ZIP_DEFLATED, ZipFile

from bs4 import BeautifulSoup
from assemble_wayback import MAX_RECORD, MAX_TOTAL, file_hash, member
from import_common import canonical_zip, parse
from official_navigation import official_address, official_scheme_counterpart, mark_navigation_fallback
from localized_official_images import (_keys, _file, _image, _generation,
    _checked_pixels, decode_rgba, json_bytes, sha, generation_metadata, SAFE_FILE,
    NATIVE_METHOD, _native_generation)

SCOPE = 'pandorasaga.com/'
VARIANT = '2020'
KIND = 'localized-header-image'
STATUS = 'reviewed-official-2020-header-localization'
PREFIX = re.compile(r'raw_import/pandorasaga\.com--[0-9a-f]{8}/clean/')
PAGE = re.compile(r'raw_import/pandorasaga\.com--[0-9a-f]{8}/clean/pages/[0-9a-f]{24}\.html')
SOURCE_PACKAGE = {'sha256': 'e6126dabf663e67618ebbda42195642f84c492f2713dcbe782a93821e4456c5c', 'bytes': 497514}
SOURCE_SWF = {'file': 'sources/header-2020.swf', 'url': 'https://pandorasaga.com/flash/menu.swf',
    'capture': '20191004200032', 'bytes': 94732,
    'sha256': '0df26f11830717ca7a31eec00111b482095165239d430706c3ee3429b205acc2'}
FRAME = {'file': 'rendered/header-2020-main3-sub1.png', 'format': 'PNG', 'width': 900, 'height': 300,
    'bytes': 193282, 'sha256': '2e59b5f49163f3cff5bac2a8a99a32ab25db2f2fe370b54f818776197db49e41'}
RENDERER = {'name': 'JPEXS Free Flash Decompiler', 'version': '26.6.0',
    'distributionSha256': '91ca988d223ba111e0c73b70b2c4929e1d042083cae9c5be13bf605c5f5c2615',
    'method': 'static-rendered-frame', 'actionScriptExecuted': False,
    'mainFrame': 3, 'subFrame': 1, 'ignoreBackground': True}

# Native lettering areas only: six pale-strip labels and three logo lines.
# Borders, dividers, shield outline and the remaining artwork are not editable.
TEXT_RECTANGLES = [[12 + 150*i, 22, 142 + 150*i, 47] for i in range(6)] + [
    [274, 106, 642, 174], [341, 171, 570, 233], [374, 229, 541, 255]]
GROUP_LABELS = ('Начало игры', 'Данные игры', 'Магазин', 'Мой кабинет', 'Сообщество', 'Поддержка')
LETTERING = (*GROUP_LABELS, 'ПАНДОРА', 'САГА', 'Пандора Сага')
LOGO_LETTERING = ('PANDORA', 'SAGA', 'パンドラサーガ')

# Character IDs, columns and destinations were checked against the pinned SWF
# placement tags and decompiled getURL strings, without executing the actions.
MENU = {
    29: (1, '/start_guide/start_guide_1_01.html', 'Что такое Pandora Saga?'),
    30: (1, '/start_guide/start_guide_2_01.html', 'Как начать игру'),
    31: (1, '/start_guide/start_guide_3_01.html', 'Обучение'),
    32: (2, '/game_data/game_data_1_01_01.html', 'Навыки'),
    33: (2, '/game_data/game_data_1_02_01.html', 'Предметы'),
    34: (2, '/game_data/game_data_1_03_01.html', 'Карты'),
    35: (2, '/game_data/game_data_1_04_01.html', 'Руководства'),
    36: (2, '/game_data/game_data_2_01.html', 'Расы'),
    37: (2, '/game_data/game_data_3_01.html', 'Профессии'),
    38: (2, '/game_data/game_data_4_01.html', 'Войны и PvP'),
    58: (2, '/sp/event/index.html', 'Масштабные войны'),
    39: (3, '/buy_point.action', 'Магазин очков'),
    40: (3, '/shop/shop_item_list.action?code=RECOMMEND', 'Магазин предметов'),
    41: (3, '/shop/shop_3_01.html', 'Мини-игры'),
    42: (4, '/mypage/mypage1_1.html', 'Руководство по личному кабинету'),
    43: (4, '/mypage/update.action', 'Просмотр и изменение данных'),
    44: (4, '/mypage/purchase_log_list.action', 'История покупок'),
    45: (4, '/mypage/itembox_list.action', 'Хранилище предметов'),
    46: (4, '/mypage/serial_input.action', 'Ввод серийного номера'),
    47: (4, '/mileage_item_list.action', 'Бонусная программа'),
    48: (5, '/community/fal_total_clan_1.html', 'Рейтинги'),
    49: (5, '/community/fansite_list.action', 'Фан-сайты'),
    50: (5, '/community/screen_shot_list.action', 'Галерея'),
    51: (5, '/community/enquete_list.action', 'Опросы'),
    59: (5, 'https://twitter.com/mmopandorasaga', 'Официальный Twitter'),
    53: (6, '/support/support_1_01.html', 'Частые вопросы'),
    54: (6, '/reminder_input.action', 'Восстановление пароля'),
    55: (6, '/support/support_3_01.html', 'Связь с поддержкой'),
    56: (6, '/support/support_4_01.html', 'Игровые мастера'),
    57: (6, '/support/support_5_01.html', 'Правила и политика'),
    52: (6, '/top/information_detail.action?id=4340', 'Известные ошибки'),
    60: (6, '/support/support_6_01_01.html', 'Карта сайта'),
}
ACCOUNT_ACTIONS = frozenset({39, 43, 44, 45, 46, 47, 54})
EXTERNAL_ACTIONS = frozenset({59})

HEADER_CSS = '''
#header:has(.archive-official-2020-header){overflow:visible!important;position:relative;z-index:20}
.archive-official-2020-header{position:relative!important;width:900px!important;height:300px!important;overflow:visible!important;font:13px/1.35 Arial,sans-serif;color:#fff4db}
.archive-official-2020-header>img{display:block!important;width:900px!important;height:300px!important;max-width:none!important;margin:0!important;border:0!important}
.archive-2020-nav{position:absolute!important;left:3px;top:14px;width:894px;height:39px;display:grid;grid-template-columns:repeat(6,1fr);margin:0;padding:0;z-index:30}
.archive-2020-nav>details{position:relative;margin:0;padding:0;border:0;min-width:0;background:none;color:inherit}
.archive-2020-nav>details>summary{display:block;box-sizing:border-box;height:39px;margin:0;padding:0;background:transparent!important;color:transparent;cursor:pointer;list-style:none;border:0}
.archive-2020-nav>details>summary::-webkit-details-marker{display:none}
.archive-2020-hit-label{position:absolute!important;width:1px!important;height:1px!important;padding:0!important;margin:-1px!important;overflow:hidden!important;clip:rect(0,0,0,0)!important;white-space:nowrap!important;border:0!important}
.archive-2020-nav>details[open]{z-index:50}
.archive-2020-nav>details[open]>summary,.archive-2020-nav>details>summary:hover{box-shadow:inset 0 0 0 2px #8c744788}
.archive-2020-menu{position:absolute;top:40px;left:0;min-width:215px;max-width:275px;padding:5px;border:1px solid #736b58;border-radius:2px;background:#17120ef5;box-shadow:0 5px 15px #0008;font:13px/1.35 Arial,sans-serif;text-align:left;white-space:normal}
.archive-2020-nav>details:nth-last-child(-n+2)>.archive-2020-menu{left:auto;right:0}
.archive-2020-menu>a,.archive-2020-menu>span{display:block;box-sizing:border-box;padding:7px 9px;margin:0;color:#fff4db;background:none;border:0;text-decoration:none;font:13px/1.35 Arial,sans-serif;white-space:normal}
.archive-2020-menu>a:hover{background:#473f31;color:white;text-decoration:underline}
.archive-2020-menu>span[aria-disabled=true]{color:#a7a49c;cursor:default}
.archive-2020-home{position:absolute;left:235px;top:58px;width:430px;height:222px;border:0;background:none;color:transparent;text-decoration:none}
.archive-official-2020-header :is(a,summary):focus-visible{outline:2px solid #ad862d!important;outline-offset:2px;box-shadow:0 0 0 4px #fff9}
html[data-reader-readable] #header:has(.archive-official-2020-header){width:auto!important;height:auto!important;max-width:100%!important}
html[data-reader-readable] .archive-official-2020-header{width:100%!important;min-width:0!important;max-width:100%!important;height:auto!important;display:flex;flex-wrap:wrap;gap:8px}
html[data-reader-readable] .archive-official-2020-header>img{width:100%!important;max-width:100%!important;height:auto!important;flex:0 0 100%}
html[data-reader-readable] .archive-2020-home{position:static!important;display:block!important;width:auto!important;height:auto!important;padding:7px 10px;color:#145c94!important;background:#f3ead4}
html[data-reader-readable] .archive-2020-hit-label{position:static!important;width:auto!important;height:auto!important;margin:0!important;overflow:visible!important;clip:auto!important;white-space:normal!important;color:inherit}
html[data-reader-readable] .archive-2020-nav{position:relative!important;left:auto!important;top:auto!important;width:100%!important;height:auto!important;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:5px;flex:0 0 100%}
html[data-reader-readable] .archive-2020-nav>details>summary{height:auto;min-height:39px;padding:8px;color:#493720;background:#f3ead4!important}
html[data-reader-readable] .archive-2020-menu{position:static!important;min-width:0!important;max-width:none!important;width:auto!important;box-shadow:none;background:#f3ead4!important}
html[data-reader-readable] .archive-2020-menu>a{color:#145c94}
'''.strip()


def load_source_bytes(data):
    """Authenticate the entire retained source package before reading members."""
    if len(data) != SOURCE_PACKAGE['bytes'] or sha(data) != SOURCE_PACKAGE['sha256']:
        raise ValueError('Unpinned 2020 header source package')
    with ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
        if (len(infos) != len({i.filename for i in infos}) or not 1 <= len(infos) <= 64
                or any(i.file_size > MAX_RECORD for i in infos)
                or sum(i.file_size for i in infos) > 4 * MAX_RECORD
                or any(n.startswith('/') or '..' in n.split('/') for n in archive.namelist())):
            raise ValueError('Unsafe 2020 header source inventory')
        files = {i.filename: member(archive, i.filename, MAX_RECORD) for i in infos}
    manifest = json.loads(files.get('manifest.json', b''))
    if (manifest.get('version') != 1 or manifest.get('sourceSha256') != SOURCE_SWF['sha256']
            or manifest.get('imageSha256') != FRAME['sha256'] or manifest.get('actionScriptExecuted') is not False
            or manifest.get('rendererDistributionSha256') != RENDERER['distributionSha256']):
        raise ValueError('Invalid 2020 header source lineage')
    inventory = manifest.get('files', [])
    if (not isinstance(inventory, list) or len(inventory) != len(files) - 1
            or {r.get('file') for r in inventory} != set(files) - {'manifest.json'}):
        raise ValueError('Incomplete 2020 header source inventory')
    for row in inventory:
        raw = files[row['file']]
        if len(raw) != row.get('bytes') or sha(raw) != row.get('sha256'):
            raise ValueError('2020 header source member hash mismatch')
    for spec in (SOURCE_SWF, FRAME):
        raw = files.get(spec['file'], b'')
        if len(raw) != spec['bytes'] or sha(raw) != spec['sha256']:
            raise ValueError('2020 header source differs from pinned input')
    decode_rgba(files[FRAME['file']], FRAME)
    proof = json.loads(files['renderer-report.json'])
    if any(proof.get('renderer', {}).get(k) != v for k, v in RENDERER.items()):
        raise ValueError('2020 header static renderer proof differs')
    menu = json.loads(files['menu-ru.json'])
    if (menu.get('sourceSwfSha256') != SOURCE_SWF['sha256'] or menu.get('actionScriptExecuted') is not False
            or len(menu.get('items', [])) != 32 or menu.get('home', {}).get('url') != '/index.action'):
        raise ValueError('Invalid 2020 header menu proof')
    rows = {r['characterId']: r for r in menu['items']}
    if set(rows) != set(MENU):
        raise ValueError('Incomplete 2020 header menu')
    for ident, (group, url, label) in MENU.items():
        row = rows[ident]
        if (row.get('groupIndex'), row.get('url'), row.get('labelRussian')) != (group, url, label):
            raise ValueError('2020 header menu differs from reviewed source')
    return {'sha256': sha(data), 'image': files[FRAME['file']], 'menu': menu, 'files': files}


def load_bundle(path):
    path = Path(path)
    with ZipFile(path) as archive:
        infos = archive.infolist()
        if (len(infos) != len({i.filename for i in infos}) or not 1 <= len(infos) <= 12
                or any(i.file_size > MAX_RECORD for i in infos) or sum(i.file_size for i in infos) > MAX_TOTAL
                or any(i.filename != 'manifest.json' and not SAFE_FILE.fullmatch(i.filename) for i in infos)):
            raise ValueError('Unsafe 2020 header localization inventory')
        files = {i.filename: member(archive, i.filename, MAX_RECORD) for i in infos}
    manifest = json.loads(files.get('manifest.json', b''))
    _keys(manifest, ('version', 'status', 'sourceHeaderBundle', 'header'))
    if (type(manifest['version']) is not int or manifest['version'] != 1 or manifest['status'] != STATUS
            or files['manifest.json'] != json_bytes(manifest)):
        raise ValueError('Invalid 2020 header localization manifest')
    expected = {'manifest.json'}
    _keys(manifest['sourceHeaderBundle'], ('file', 'sha256', 'bytes'))
    source = load_source_bytes(_file(manifest['sourceHeaderBundle'], files, expected, 'sources'))
    item = manifest['header']
    _keys(item, ('variant', 'kind', 'original', 'localized', 'allowedTextRectangles', 'translations', 'reviewed', 'generation'))
    if (item['variant'], item['kind']) != (VARIANT, KIND) or item['reviewed'] is not True:
        raise ValueError('Unreviewed 2020 header lettering')
    before = _image(item['original'], files, expected, 'originals')
    if (any(item['original'][k] != FRAME[k] for k in ('sha256', 'bytes', 'width', 'height', 'format'))
            or files[item['original']['file']] != source['image']):
        raise ValueError('2020 header original differs from its pinned frame')
    after = _image(item['localized'], files, expected, 'localized')
    if (item['localized']['format'], item['localized']['width'], item['localized']['height']) != ('PNG', 900, 300):
        raise ValueError('2020 header localized canvas changed')
    if item['allowedTextRectangles'] != TEXT_RECTANGLES:
        raise ValueError('2020 header lettering mask differs from reviewed native regions')
    translations = item['translations']
    if not isinstance(translations, list) or len(translations) != len(LETTERING):
        raise ValueError('Incomplete 2020 header lettering translations')
    for index, translation in enumerate(translations):
        _keys(translation, ('source', 'ru', 'rectangle'))
        if (translation['ru'] != LETTERING[index] or translation['rectangle'] != index
                or not isinstance(translation['source'], str) or not translation['source'].strip()):
            raise ValueError('Unreviewed 2020 header lettering translation')
        if index < 6 and translation['source'] != source['menu']['groups'][index]['labelJapanese']:
            raise ValueError('2020 header group translation has another source')
        if index >= 6 and translation['source'] != LOGO_LETTERING[index - 6]:
            raise ValueError('2020 header logo translation has another source')
    if item['generation'].get('method') == NATIVE_METHOD:
        _native_generation(item, files, expected)
    else:
        _generation(item['generation'], files, expected, 'imagegen-text-replacement-and-pixel-preservation')
        recipe = item['generation'].get('pixelPreservation', {})
        if recipe.get('copyChannels') != 'rgb' or recipe.get('alpha') != 'original' or 'textRegions' not in recipe:
            raise ValueError('2020 header requires reviewed crop mapping and unchanged original alpha')
    check = _checked_pixels(before, after, 900, 300, TEXT_RECTANGLES, item['generation'])
    if set(files) != expected:
        raise ValueError('Unexpected 2020 header localization members')
    with TemporaryDirectory(prefix='official-2020-canonical-') as td:
        canonical = Path(td) / 'bundle.zip'; canonical_zip(path, canonical)
        if file_hash(canonical) != file_hash(path):
            raise ValueError('2020 header bundle is not canonical')
    return {'sha256': file_hash(path), 'manifest': manifest, 'files': files, 'source': source, 'pixelCheck': check}


def create_bundle(manifest, files, output):
    output = Path(output)
    if output.exists() or 'manifest.json' in files:
        raise ValueError('Use a new 2020 header output and separate manifest')
    with TemporaryDirectory(prefix='official-2020-build-') as td:
        raw, canonical = Path(td) / 'raw.zip', Path(td) / 'canonical.zip'
        with ZipFile(raw, 'w', ZIP_DEFLATED) as archive:
            archive.writestr('manifest.json', json_bytes(manifest))
            for name, file in files.items(): archive.writestr(name, Path(file).read_bytes())
        canonical_zip(raw, canonical); load_bundle(canonical)
        with output.open('xb') as destination: destination.write(canonical.read_bytes())
    return load_bundle(output)


def asset(prefix, bundle):
    if bundle is None: return None
    if not PREFIX.fullmatch(prefix): raise ValueError('2020 header outside official derivative namespace')
    item = bundle['manifest']['header']; image = item['localized']
    return {'path': prefix + 'assets/' + sha(('official-2020-header:' + bundle['sha256']).encode())[:24] + '.png',
        'kind': KIND, 'variant': VARIANT, **{k: image[k] for k in ('sha256', 'bytes', 'width', 'height', 'format')},
        'source': {k: v for k, v in SOURCE_SWF.items() if k != 'file'},
        'originalFrame': {k: v for k, v in FRAME.items() if k != 'file'}, 'renderer': RENDERER.copy(),
        'sourceHeaderBundleSha256': bundle['source']['sha256'], 'localizationBundleSha256': bundle['sha256'],
        'allowedTextRectangles': deepcopy(TEXT_RECTANGLES), 'translationsCount': len(item['translations']),
        'translationsSha256': sha(json_bytes(item['translations'])), 'generation': generation_metadata(item['generation']),
        'pixelCheck': bundle['pixelCheck']}


def image_bytes(bundle):
    return bundle['files'][bundle['manifest']['header']['localized']['file']]


def validate_asset(record, data, bundle):
    if bundle is None: raise ValueError('2020 header requires its verified localization bundle')
    prefix = record.get('path', '').split('/assets/', 1)[0] + '/'
    if record != asset(prefix, bundle) or data != image_bytes(bundle):
        raise ValueError('2020 header differs from its verified lettering bundle')


def matches_template(raw, record, scope):
    address = official_address(record.get('actual'))
    stamp = record.get('timestamp', '')
    if (scope != SCOPE or not address or record.get('status') != 'downloaded' or record.get('format') != 'html'
            or not isinstance(stamp, str) or not re.fullmatch(r'\d{14}', stamp) or not '2014' <= stamp[:4] <= '2020'
            or sha(raw) != record.get('sha256')): return False
    try: soup, _ = parse(raw, record.get('charset'))
    except (ValueError, UnicodeError): return False
    # The portal homepage adds #container; the retained inner pages omit it.
    # Both use these two nested 900px template wrappers around the same header.
    if (any(len(soup.select(selector)) != 1 for selector in ('#container_out01', '#container_out02', '#header'))
            or len(soup.select('#container')) > 1):
        return False
    outside, inside, header = (soup.select_one(selector) for selector in ('#container_out01', '#container_out02', '#header'))
    if outside not in inside.parents or inside not in header.parents: return False
    styles = [official_address(urljoin(address.geturl(), link.get('href', ''))) for link in soup.find_all('link') if 'stylesheet' in link.get('rel', [])]
    if not any(s and s.path == '/css/style.css' and not s.query for s in styles): return False
    roots = header.find_all('object', recursive=False)
    if len(roots) != 1 or len(header.find_all('object')) != 2 or header.find('embed'): return False
    outer = roots[0]; inner = outer.find_all('object')
    if (outer.get('id'), outer.get('width'), outer.get('height')) != ('FlashID', '900', '300') or len(inner) != 1:
        return False
    inner = inner[0]
    if (inner.get('data'), inner.get('type'), inner.get('width'), inner.get('height')) != ('/flash/menu.swf', 'application/x-shockwave-flash', '900', '300'):
        return False
    def params(obj):
        rows = [(p.get('name', '').lower(), p.get('value')) for p in obj.find_all('param', recursive=False)]
        return dict(rows) if len(rows) == len({k for k, _ in rows}) else {}
    a, b = params(outer), params(inner)
    return a.get('movie') == '/flash/menu.swf' and a.get('wmode') == b.get('wmode') == 'transparent'


def destination(address, pages, captures, actuals):
    for candidate in (address, official_scheme_counterpart(address, pages)):
        if not candidate: continue
        path = pages.get(candidate); actual = official_address(actuals.get(candidate)); expected = official_address(candidate)
        stamp = captures.get(candidate, '')
        if (isinstance(path, str) and PAGE.fullmatch(path) and actual and expected
                and (actual.path, actual.query) == (expected.path, expected.query)
                and isinstance(stamp, str) and re.fullmatch(r'\d{14}', stamp)):
            binding = None if candidate == address else {'kind': 'official-opposite-scheme-navigation',
                'originalUrl': address, 'destinationUrl': candidate, 'destinationActualUrl': actual.geturl(),
                'path': path, 'capture': stamp}
            return path, binding
    return None, None


def insert_header(data, raw, record, scope, page_path, pages_by_url, bundle, page_captures=None, page_actual_urls=None):
    if bundle is None or not PAGE.fullmatch(page_path) or not matches_template(raw, record, scope):
        return data, None, None
    text = data.decode('utf-8'); soup = BeautifulSoup(text, 'html.parser')
    targets = soup.select('#header')
    if (len(targets) != 1 or soup.select('.archive-official-2020-header') or soup.select('#archive-2020-header-style')
            or soup.head is None): return data, None, None
    target = targets[0]; children = target.find_all(True)
    if (len(children) != 1 or children[0].name != 'span' or children[0].get('class') != ['archive-inactive']
            or children[0].get_text() != '[Исторический активный блок отключён]'): return data, None, None
    old = str(target)
    if text.count(old) != 1 or len(re.findall(r'</head\s*>', text, re.I)) != 1: return data, None, None
    derivative = asset(page_path.rsplit('pages/', 1)[0], bundle)
    wrapper = soup.new_tag('div', attrs={'class': 'archive-official-2020-header', 'data-header-variant': VARIANT})
    picture = soup.new_tag('img', src=posixpath.relpath(derivative['path'], posixpath.dirname(page_path)),
        width='900', height='300', alt='Пандора Сага — официальный сайт')
    wrapper.append(picture); links = []
    def link(ident, relative, label):
        address = urljoin(record['actual'], relative); reason = None
        if ident in ACCOUNT_ACTIONS: reason = 'historical-account-action'
        elif ident in EXTERNAL_ACTIONS: reason = 'outside-official-scope'
        path, binding = (None, None) if reason else destination(address, pages_by_url, page_captures or {}, page_actual_urls or {})
        node = soup.new_tag('a' if path else 'span', id='archive-2020-menu-' + str(ident))
        if path:
            node['href'] = posixpath.relpath(path, posixpath.dirname(page_path))
            if binding: mark_navigation_fallback(node, binding)
        else:
            node['aria-disabled'] = 'true'
            node['data-archive-disabled-reason'] = reason or 'not-retained'
            node['title'] = label + (' — историческая функция личного кабинета' if reason == 'historical-account-action' else
                ' — внешний ресурс' if reason else ' — страница ещё не сохранена в архиве')
        node.string = label
        links.append({'characterId': ident, 'originalUrl': address, 'path': path,
            **({'disabledReason': reason or 'not-retained'} if not path else {}),
            **({'navigationFallback': binding} if binding else {})})
        return node
    home = link(10, '/index.action', 'Главная страница'); home['class'] = ['archive-2020-home']; home['aria-label'] = 'Главная страница Пандора Сага'
    home.clear(); label = soup.new_tag('span', attrs={'class': 'archive-2020-hit-label'}); label.string = 'Главная страница'; home.append(label); wrapper.append(home)
    nav = soup.new_tag('nav', attrs={'class': 'archive-2020-nav', 'aria-label': 'Меню официального сайта'})
    for group_index, title in enumerate(GROUP_LABELS, 1):
        details = soup.new_tag('details', attrs={'name': 'archive-official-2020-menu'}); summary = soup.new_tag('summary')
        label = soup.new_tag('span', attrs={'class': 'archive-2020-hit-label'}); label.string = title; summary.append(label); details.append(summary)
        panel = soup.new_tag('div', attrs={'class': 'archive-2020-menu'})
        for ident, (group, relative, title) in MENU.items():
            if group == group_index: panel.append(link(ident, relative, title))
        details.append(panel); nav.append(details)
    wrapper.append(nav); target.clear(); target.append(wrapper)
    style = soup.new_tag('style', id='archive-2020-header-style'); style.string = HEADER_CSS
    result = text.replace(old, str(target), 1)
    result = re.sub(r'</head\s*>', lambda match: str(style) + match[0], result, count=1, flags=re.I)
    metadata = {'kind': KIND, 'variant': VARIANT, 'sourceRawSha256': record['sha256'], 'sourceCapture': record['timestamp'],
        'bundleSha256': bundle['source']['sha256'], 'imageLocalizationBundleSha256': bundle['sha256'],
        'imageLocalized': True, 'assetPath': derivative['path'], 'menuEntries': len(links), 'publicMenuTargets': 24,
        'accountActionsDisabled': 7, 'externalActionsDisabled': 1, 'addedRussianLabels': len(links) + len(GROUP_LABELS),
        'localLinks': sum(bool(row['path']) for row in links), 'unavailableLinks': sum(not row['path'] for row in links),
        'navigationFallbackLinks': sum('navigationFallback' in row for row in links), 'links': links,
        'presentationPolicy': 'latest-retained-menu-for-matching-900x300-template'}
    return result.encode('utf-8'), metadata, derivative
