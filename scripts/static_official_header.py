"""Reviewed static frames of two official Flash headers, with local HTML menus.

No SWF or ActionScript executes here or enters the private review. The optional
input bundle retains exact source SWFs, menu files and externally rendered PNGs
with provenance; only the two verified raster derivatives enter the review.
"""
import argparse
from copy import deepcopy
import hashlib
import io
import json
import posixpath
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin, urlsplit
from zipfile import ZipFile, ZIP_DEFLATED

from bs4 import BeautifulSoup
from assemble_wayback import member, file_hash, MAX_RECORD
from import_common import canonical_zip
from official_navigation import official_address,official_scheme_counterpart,mark_navigation_fallback

SCOPE = 'pandorasaga.com/'
PREFIX = re.compile(r'raw_import/pandorasaga\.com--[0-9a-f]{8}/clean/')
PAGE = re.compile(r'raw_import/pandorasaga\.com--[0-9a-f]{8}/clean/pages/[0-9a-f]{24}\.html')
RENDERER = {
    'name': 'JPEXS Free Flash Decompiler', 'version': '26.6.0',
    'distributionSha256': '91ca988d223ba111e0c73b70b2c4929e1d042083cae9c5be13bf605c5f5c2615',
    'method': 'static-rendered-frame', 'actionScriptExecuted': False,
}
HEADERS = {
    '2010': {
        'swf': {'file': 'sources/header-2010.swf', 'url': 'http://pandorasaga.com/header.swf',
                'capture': '20101127091624', 'bytes': 445657,
                'sha256': '9534c26404bc1b3de1bd9d8cb99eba56cf8a7859cd008f92f81b8c664a913c2c'},
        'menu': {'file': 'sources/menu-2010.txt', 'url': 'http://pandorasaga.com/menu.txt',
                 'capture': '20101127090226', 'bytes': 6077,
                 'sha256': '2a5612af8f30fdef3a3b7def269091bf3c0b4db765508930772576faf669c437'},
        'image': {'file': 'rendered/header-2010.png', 'format': 'PNG', 'width': 1060, 'height': 340,
                  'mainFrame': 1, 'subFrame': 60, 'bytes': 818009,
                  'sha256': '1f3befcbfc44b45a6ae294dd50415d5202accfda9c5196b45de3c31fb5d888a8'},
    },
    '2013': {
        'swf': {'file': 'sources/header-2013.swf', 'url': 'http://pandorasaga.com/header.swf',
                'capture': '20130501113921', 'bytes': 207897,
                'sha256': '04a3b133619503305ccb4b1dd17712fbc357ba36ef4f04bfa412882ebae43550'},
        'menu': {'file': 'sources/menu-2013.txt', 'url': 'http://pandorasaga.com/menu.txt',
                 'capture': '20130501030813', 'bytes': 6091,
                 'sha256': 'd2caf82aaeac86c68ab498571edd416d7f8cfbdf970f7e72b15ff9668b43f2c7'},
        'image': {'file': 'rendered/header-2013.png', 'format': 'PNG', 'width': 1060, 'height': 340,
                  'mainFrame': 1, 'subFrame': 19, 'bytes': 217896,
                  'sha256': '76ec5789de2317783220c1bf339964625a05b294135b091eb0697ebee3ac6788'},
    },
}

# Reviewed labels from the two exact cp932 menu.txt files. Group labels come
# from the matching six graphic labels in the original Flash navigation strip.
MENU_LABELS = {
    '00_01': ('LOGO', 'Главная страница'),
    '00_02': ('クライアントダウンロード', 'Скачать клиент'),
    '01_01': ('パンドラサーガとは？', 'Что такое Pandora Saga?'),
    '01_02': ('ゲームの始め方', 'Как начать игру'),
    '01_03': ('操作方法', 'Управление'),
    '01_04': ('ゲーム内のマナー', 'Правила поведения в игре'),
    '01_05': ('チュートリアル', 'Обучение'),
    '02_01': ('種族紹介', 'Расы'), '02_02': ('職業紹介', 'Профессии'),
    '02_03': ('スキル', 'Навыки'), '02_04': ('アイテム', 'Предметы'),
    '02_05': ('モンスター', 'Монстры'), '02_06': ('マップ', 'Карты'),
    '02_07': ('戦争・対人戦', 'Войны и PvP'), '02_08': ('ガイド', 'Руководства'),
    '02_09': ('用語集', 'Словарь терминов'),
    '03_01': ('ポイントショップ', 'Магазин очков'),
    '03_02': ('アイテムショップ', 'Магазин предметов'), '03_03': ('ミニゲーム', 'Мини-игры'),
    '04_01': ('マイページガイド', 'Руководство по личному кабинету'),
    '04_02': ('会員情報参照・変更', 'Просмотр и изменение данных'),
    '04_03': ('購入履歴', 'История покупок'), '04_04': ('アイテムボックス', 'Хранилище предметов'),
    '04_05': ('シリアル番号入力', 'Ввод серийного номера'), '04_06': ('マイレージ', 'Бонусная программа'),
    '05_01': ('ランキング', 'Рейтинги'), '05_02': ('ファンサイトリンク', 'Фан-сайты'),
    '05_03': ('ライブラリ', 'Галерея'), '05_04': ('メルマガ', 'Рассылка'), '05_05': ('アンケート', 'Опросы'),
    '06_01': ('よくある質問', 'Частые вопросы'), '06_02': ('サポート窓口', 'Связь с поддержкой'),
    '06_03': ('既知不具合', 'Известные ошибки'), '06_04': ('GM紹介', 'Игровые мастера'),
    '06_05': ('ルール＆ポリシー', 'Правила и политика'), '06_06': ('サイトマップ', 'Карта сайта'),
}
GROUP_LABELS = ('Новичкам', 'Данные игры', 'Магазин', 'Мой кабинет', 'Сообщество', 'Поддержка')

HEADER_CSS = '''
.header:has(.archive-official-header){overflow:visible!important;position:relative;z-index:20}
.archive-official-header{position:relative!important;width:1060px!important;height:340px!important;overflow:visible!important;font:13px/1.35 Arial,sans-serif;color:#f8eaca}
.archive-official-header>img{display:block!important;width:1060px!important;height:340px!important;max-width:none!important;margin:0!important;border:0!important}
.archive-header-nav{position:absolute!important;left:287px;top:278px;width:677px;height:34px;display:grid;grid-template-columns:repeat(6,1fr);margin:0;padding:0;z-index:30}
.archive-header-nav>details{position:relative;margin:0;padding:0;border:0;min-width:0;background:none;color:inherit}
.archive-header-nav>details>summary{display:flex;align-items:center;justify-content:center;box-sizing:border-box;height:34px;margin:0 4px;padding:0 2px;background:linear-gradient(#1b4c4e,#092d31);color:#fff3d3;font:bold 12px/1.2 Arial,sans-serif;cursor:pointer;list-style:none;text-align:center;white-space:nowrap;border:0;border-radius:2px}
.archive-header-nav>details>summary::-webkit-details-marker{display:none}
.archive-header-nav>details[open]{z-index:50}
.archive-header-nav>details[open]>summary,.archive-header-nav>details>summary:hover{background:linear-gradient(#376362,#123b3d);color:white}
.archive-header-menu{position:absolute;top:36px;left:0;min-width:225px;max-width:280px;padding:5px;border:1px solid #ab8f52;border-radius:3px;background:#1a302f;box-shadow:0 5px 15px #0008;font:13px/1.35 Arial,sans-serif;text-align:left;white-space:normal}
.archive-header-nav>details:nth-last-child(-n+2)>.archive-header-menu{left:auto;right:0}
.archive-header-menu>a,.archive-header-menu>span{display:block;box-sizing:border-box;padding:7px 9px;margin:0;color:#ffedc5;background:none;border:0;text-decoration:none;font:13px/1.35 Arial,sans-serif;white-space:normal}
.archive-header-menu>a:hover{background:#35524c;color:white;text-decoration:underline}
.archive-header-menu>span[aria-disabled=true]{color:#a7aaa0;cursor:default}
.archive-official-header :is(a,summary):focus-visible{outline:2px solid #fff3a5!important;outline-offset:2px;box-shadow:0 0 0 4px #16342f}
.archive-header-home{position:absolute;left:492px;top:90px;width:266px;height:165px;border:0;background:none;color:#fff4d8;text-decoration:none}
.archive-header-home-label{position:absolute;bottom:0;left:50%;transform:translateX(-50%);white-space:nowrap;background:#16342fed;border:1px solid #ab8f52;border-radius:3px;padding:4px 8px;opacity:0}
.archive-header-home:hover>.archive-header-home-label,.archive-header-home:focus-visible>.archive-header-home-label{opacity:1}
.archive-header-download{position:absolute;left:107px;top:174px;width:144px;height:53px;display:flex;align-items:center;justify-content:center;box-sizing:border-box;padding:2px 6px;transform:rotate(-2deg);background:linear-gradient(#695539,#59462e);border:0;border-radius:0;color:#e8ad89!important;text-decoration:none!important;text-align:center;text-transform:uppercase;font:bold 20px/1.02 Arial,sans-serif;letter-spacing:0;text-shadow:-1px -1px 0 #f7dfb3,1px 1px 0 #2b1d13,2px 2px 2px #24170d}
.archive-header-download[href]:hover{filter:brightness(1.15)}
.archive-official-header-2013>.archive-header-home{left:335px;top:0;width:400px;height:195px}
.archive-official-header-2013>.archive-header-download{left:83px;top:232px;width:178px;height:68px;transform:rotate(-3deg);font-size:24px}
.archive-header-download[aria-disabled=true]{color:#c4b393!important;cursor:default}
html[data-reader-readable] .header:has(.archive-official-header){width:auto!important;height:auto!important;max-width:100%!important}
html[data-reader-readable] .archive-official-header{width:100%!important;min-width:0!important;max-width:100%!important;height:auto!important;display:flex;flex-wrap:wrap;gap:8px}
html[data-reader-readable] .archive-official-header>img{width:100%!important;max-width:100%!important;height:auto!important;flex:0 0 100%}
html[data-reader-readable] .archive-official-header>.archive-header-home,html[data-reader-readable] .archive-official-header>.archive-header-download{position:static!important;display:block!important;width:auto!important;min-width:0!important;height:auto!important;max-width:100%!important;margin:0;padding:7px 10px;font:14px/1.35 Arial,sans-serif;background:#f3ead4!important;color:#145c94!important;text-shadow:none;transform:none!important;text-transform:none;filter:none}
html[data-reader-readable] .archive-official-header .archive-header-home-label{position:static!important;display:inline!important;transform:none!important;opacity:1!important;white-space:normal!important;background:none!important;border:0;padding:0}
html[data-reader-readable] .archive-official-header>.archive-header-nav{position:relative!important;left:auto!important;top:auto!important;width:100%!important;height:auto!important;display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:5px;flex:0 0 100%}
html[data-reader-readable] .archive-header-nav>details>.archive-header-menu{position:static!important;min-width:0!important;max-width:none!important;width:auto!important;height:auto!important;box-shadow:none;background:#f3ead4!important}
html[data-reader-readable] .archive-header-nav>details>summary{white-space:normal!important;min-height:34px;height:auto!important;padding:7px 3px}
'''.strip()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def bundle_manifest():
    return {'version': 1, 'status': 'reviewed-official-header-derivation',
            'renderer': deepcopy(RENDERER), 'variants': deepcopy(HEADERS)}


def parse_menu(raw):
    text = raw.decode('cp932')
    if text.encode('cp932') != raw:
        raise ValueError('Menu text did not round-trip')
    records = {}
    label = ''
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('■'):
            label = line[1:].strip()
        match = re.fullmatch(r'&(url|target|title)(\d{2}_\d{2})=([^&\r\n]*)&', line)
        if not match:
            continue
        field, key, value = match.groups()
        row = records.setdefault(key, {'key': key})
        if field in row:
            raise ValueError('Duplicate menu field')
        row[field] = value
        if field == 'url':
            row['labelJapanese'] = label
    if set(records) != set(MENU_LABELS):
        raise ValueError('Unexpected official menu entries')
    result = []
    for key, row in sorted(records.items()):
        japanese, russian = MENU_LABELS[key]
        url = urlsplit(row.get('url', ''))
        if (row.get('labelJapanese') != japanese or row.get('target') != '_top' or
            not row.get('url', '').startswith('/') or row['url'].startswith('//') or
            url.scheme or url.netloc or url.fragment or not url.path or '\\' in row['url']):
            raise ValueError('Unreviewed official menu entry')
        result.append({**row, 'labelRussian': russian})
    return result


def load_header_bundle(path):
    from PIL import Image
    images, menus = {}, {}
    with ZipFile(path) as z:
        expected = {'manifest.json'} | {spec['file'] for item in HEADERS.values() for spec in item.values()}
        if set(z.namelist()) != expected or len(z.namelist()) != len(expected):
            raise ValueError('Unexpected official header bundle members')
        manifest = json.loads(member(z, 'manifest.json', MAX_RECORD))
        if manifest != bundle_manifest():
            raise ValueError('Unreviewed official header provenance')
        for variant, item in HEADERS.items():
            parts = {}
            for kind, spec in item.items():
                raw = member(z, spec['file'], MAX_RECORD)
                if len(raw) != spec['bytes'] or sha(raw) != spec['sha256']:
                    raise ValueError('Official header input hash mismatch')
                parts[kind] = raw
            with Image.open(io.BytesIO(parts['image'])) as image:
                if image.format != 'PNG' or image.size != (1060, 340) or image.mode != 'RGBA':
                    raise ValueError('Unexpected static header raster')
                image.verify()
            images[variant] = parts['image']
            menus[variant] = parse_menu(parts['menu'])
    return {'sha256': file_hash(path), 'images': images, 'menus': menus}


def create_header_bundle(files, output):
    if output.exists():
        raise ValueError('Use a new official header bundle output')
    expected = {spec['file'] for item in HEADERS.values() for spec in item.values()}
    if set(files) != expected:
        raise ValueError('Incomplete official header inputs')
    with TemporaryDirectory(prefix='static-official-header-') as td:
        raw_zip, canonical = Path(td) / 'bundle.zip', Path(td) / 'canonical.zip'
        with ZipFile(raw_zip, 'w', ZIP_DEFLATED) as z:
            z.writestr('manifest.json', json.dumps(bundle_manifest(), ensure_ascii=False, indent=2))
            for name in sorted(files):
                z.writestr(name, Path(files[name]).read_bytes())
        load_header_bundle(raw_zip)
        canonical_zip(raw_zip, canonical)
        with output.open('xb') as f:
            f.write(canonical.read_bytes())
    return load_header_bundle(output)


def header_variant(raw, record, scope):
    """Recognize only the retained 1060×340 official header and two templates."""
    source = urlsplit(record.get('actual', ''))
    stamp = record.get('timestamp', '')
    if (scope != SCOPE or record.get('status') != 'downloaded' or record.get('format') != 'html' or
        source.scheme not in ('http', 'https') or source.netloc != 'pandorasaga.com' or
        not re.fullmatch(r'\d{14}', stamp) or sha(raw) != record.get('sha256')):
        return None
    try:
        soup = BeautifulSoup(raw.decode('utf-8'), 'html.parser')
    except UnicodeDecodeError:
        return None
    old, new = soup.select('.main_body_base'), soup.select('.body_shadow')
    if len(old) == 1 and not new and '2008' <= stamp[:4] <= '2011':
        variant = '2010'
    elif len(new) == 1 and not old and stamp[:4] == '2013':
        variant = '2013'
    else:
        return None
    headers, flashes = soup.select('.header'), soup.select('#headerflash')
    if len(headers) != 1 or len(flashes) != 1 or flashes[0].parent is not headers[0]:
        return None
    objects = flashes[0].find_all('object', recursive=False)
    if len(objects) != 1 or len(flashes[0].find_all('object')) != 1:
        return None
    obj = objects[0]
    if (obj.get('width'), obj.get('height'), obj.get('id')) != ('1060', '340', 'header'):
        return None
    parameters = {}
    for param in obj.find_all('param', recursive=False):
        name = (param.get('name') or '').lower()
        if name in parameters:
            return None
        parameters[name] = param.get('value')
    embeds = obj.find_all('embed')
    if (parameters.get('movie') != '/header.swf' or parameters.get('flashvars') != 'menu_file=/menu.txt' or
        len(embeds) != 1 or (embeds[0].get('src'), embeds[0].get('width'), embeds[0].get('height'),
                             embeds[0].get('flashvars'), embeds[0].get('type')) !=
            ('/header.swf', '1060', '340', 'menu_file=/menu.txt', 'application/x-shockwave-flash')):
        return None
    return variant


def derived_asset(prefix, variant):
    if not PREFIX.fullmatch(prefix) or variant not in HEADERS:
        raise ValueError('Invalid official derivative path or variant')
    specs = HEADERS[variant]
    image = specs['image']
    return {'path': prefix + 'assets/' + image['sha256'][:24] + '.png',
            'kind': 'static-rendered-frame', 'variant': variant, 'sha256': image['sha256'],
            'bytes': image['bytes'], 'width': 1060, 'height': 340, 'format': 'PNG',
            'source': {k: v for k, v in specs['swf'].items() if k != 'file'},
            'menuSource': {k: v for k, v in specs['menu'].items() if k != 'file'},
            'renderer': {**RENDERER, 'mainFrame': image['mainFrame'], 'subFrame': image['subFrame']}}


def validate_derived_asset(record, data):
    match = re.fullmatch(r'(raw_import/pandorasaga\.com--[0-9a-f]{8}/clean/)assets/[0-9a-f]{24}\.png', record.get('path', ''))
    if (not match or record.get('variant') not in HEADERS or
        record != derived_asset(match[1], record['variant']) or
        sha(data) != record['sha256'] or len(data) != record['bytes']):
        raise ValueError('Unreviewed static official header derivative')


LOCALIZED_HEADER_CSS = '''
.archive-header-lettering-ru .archive-header-nav>details>summary{background:transparent!important;color:transparent!important;text-shadow:none!important;border-radius:0}
.archive-header-lettering-ru .archive-header-nav>details>summary:hover,.archive-header-lettering-ru .archive-header-nav>details[open]>summary{box-shadow:inset 0 0 0 1px #e4d6a8;background:#ffffff12!important}
.archive-header-lettering-ru>.archive-header-download{background:transparent!important;color:transparent!important;text-shadow:none!important}
.archive-header-lettering-ru .archive-header-hit-label{position:absolute!important;width:1px!important;height:1px!important;padding:0!important;margin:-1px!important;overflow:hidden!important;clip-path:inset(50%)!important;white-space:nowrap!important;border:0!important}
html[data-reader-readable] .archive-header-lettering-ru .archive-header-hit-label{position:static!important;width:auto!important;height:auto!important;margin:0!important;overflow:visible!important;clip-path:none!important;white-space:normal!important}
html[data-reader-readable] .archive-header-lettering-ru .archive-header-nav>details>summary{background:#1b4c4e!important;color:#fff3d3!important}
html[data-reader-readable] .archive-header-lettering-ru>.archive-header-download{background:#f3ead4!important;color:#145c94!important}
'''


def insert_header(data, raw, record, scope, page_path, pages_by_url, bundle, page_captures=None, page_actual_urls=None, localized_asset=None):
    """Insert the reviewed derivative after translation and original-link audit."""
    variant = header_variant(raw, record, scope)
    if not variant or bundle is None or not PAGE.fullmatch(page_path):
        return data, None, None
    text = data.decode('utf-8')
    soup = BeautifulSoup(text, 'html.parser')
    targets = soup.select('.header > #headerflash')
    if (len(targets) != 1 or soup.select('.archive-official-header') or
        soup.select('#archive-official-header-style') or soup.head is None):
        return data, None, None
    target = targets[0]
    children = target.find_all(True)
    if (len(children) != 1 or children[0].name != 'span' or
        children[0].get('class') != ['archive-inactive'] or
        children[0].get_text() != '[Исторический активный блок отключён]'):
        return data, None, None
    original_target = str(target)
    # A second whole-document serialization changes some malformed historical
    # <br> table parents. Replace only this exact, parsed placeholder fragment
    # and add one style before the unique head closing tag; retain all other
    # original bytes, including quirks that belong to the archived document.
    if text.count(original_target) != 1 or len(re.findall(r'</head\s*>', text, flags=re.I)) != 1:
        return data, None, None
    prefix = page_path.rsplit('pages/', 1)[0]
    asset = localized_asset or derived_asset(prefix, variant)
    if localized_asset and (asset.get('variant') != variant or asset.get('kind') != 'localized-header-image'
                            or not asset.get('path', '').startswith(prefix + 'assets/')):
        raise ValueError('Localized header does not match the selected original frame')
    image = soup.new_tag('img', src=posixpath.relpath(asset['path'], posixpath.dirname(page_path)),
                         width='1060', height='340', alt='Официальная шапка Pandora Saga')
    image['title'] = ('Статический кадр оригинальной Flash-шапки ' + variant +
                      ' года; анимация не исполняется. Для старых страниц это выбранный вариант оформления, не доказательство совпадения всех исторических кадров.')
    wrapper = soup.new_tag('div', attrs={'class': ['archive-official-header', 'archive-official-header-' + variant]})
    if localized_asset:
        wrapper['class'].append('archive-header-lettering-ru')
        image['title'] += ' Надписи заменены русскими внутри изображения; рисунок вне областей текста сохранён.'
    wrapper.append(image)
    links = []
    entries = {}
    for menu in bundle['menus'][variant]:
        address = urljoin(record['actual'], menu['url'])
        destination = pages_by_url.get(address)
        alternate = official_scheme_counterpart(address,pages_by_url)
        binding = None
        if alternate:
            candidate=pages_by_url[alternate]
            actual=official_address((page_actual_urls or {}).get(alternate))
            expected=official_address(alternate)
            capture=(page_captures or {}).get(alternate)
            if (isinstance(candidate,str) and PAGE.fullmatch(candidate) and actual and
                (actual.path,actual.query)==(expected.path,expected.query) and
                re.fullmatch(r'\d{14}',capture or '')):
                destination=candidate
                binding={'kind':'official-opposite-scheme-navigation','originalUrl':address,
                         'destinationUrl':alternate,'destinationActualUrl':actual.geturl(),
                         'path':destination,'capture':capture}
        valid = isinstance(destination, str) and PAGE.fullmatch(destination)
        # An exact retained request can contain the historical access-denied
        # document. Keep it reviewable, but do not count it as restored section
        # content or use it for an opposite-scheme navigation substitution.
        redirect = None
        exact_actual=official_address((page_actual_urls or {}).get(address))
        expected=official_address(address)
        if valid and not binding and exact_actual and expected and (exact_actual.path,exact_actual.query)!=(expected.path,expected.query):
            redirect={'kind':'recorded-archive-redirect','originalUrl':address,
                      'destinationActualUrl':exact_actual.geturl(),
                      'capture':(page_captures or {}).get(address),
                      'authenticationRequired':exact_actual.path in ('/deny.action','/login.action')}
        tag = soup.new_tag('a' if valid else 'span')
        tag['id'] = 'archive-header-menu-' + menu['key']
        tag['title'] = menu['labelRussian'] if valid else menu['labelRussian'] + ' — страница не сохранена в архиве'
        if valid:
            tag['href'] = posixpath.relpath(destination, posixpath.dirname(page_path))
            if binding:mark_navigation_fallback(tag,binding)
            if redirect and redirect['authenticationRequired']:
                tag['data-archive-service-required']='authentication'
                tag['title']=menu['labelRussian']+' — сохранена страница отказа в доступе; раздел требовал авторизации'
        else:
            tag['aria-disabled'] = 'true'
        tag.string = menu['labelRussian']
        links.append({'key': menu['key'], 'originalUrl': address, 'path': destination if valid else None,
                      **({'navigationFallback':binding} if binding and valid else {}),
                      **({'recordedRedirect':redirect} if redirect else {})})
        entries[menu['key']] = tag
    home = entries['00_01']
    home['class'] = ['archive-header-home']
    home['aria-label'] = 'Главная страница Pandora Saga'
    home.clear()
    home_label = soup.new_tag('span', attrs={'class': 'archive-header-home-label'})
    home_label.string = 'Главная страница'
    home.append(home_label)
    wrapper.append(home)
    download = entries['00_02']
    download['class'] = ['archive-header-download']
    if localized_asset:
        label = soup.new_tag('span', attrs={'class': 'archive-header-hit-label'})
        label.string = download.get_text()
        download.clear(); download.append(label)
    wrapper.append(download)
    navigation = soup.new_tag('nav', attrs={'class': 'archive-header-nav', 'aria-label': 'Меню официального сайта'})
    for i, label in enumerate(GROUP_LABELS, 1):
        group = soup.new_tag('details', attrs={'name': 'archive-official-header-menu'})
        summary = soup.new_tag('summary')
        if localized_asset:
            hit_label = soup.new_tag('span', attrs={'class': 'archive-header-hit-label'})
            hit_label.string = label
            summary.append(hit_label)
        else:
            summary.string = label
        group.append(summary)
        panel = soup.new_tag('div', attrs={'class': 'archive-header-menu'})
        for key, entry in entries.items():
            if key.startswith(f'{i:02d}_'):
                panel.append(entry)
        group.append(panel)
        navigation.append(group)
    wrapper.append(navigation)
    target.clear()
    target.append(wrapper)
    style = soup.new_tag('style', id='archive-official-header-style')
    style.string = HEADER_CSS + (LOCALIZED_HEADER_CSS if localized_asset else '')
    updated = text.replace(original_target, str(target), 1)
    updated = re.sub(r'</head\s*>', lambda match: str(style) + match[0], updated, count=1, flags=re.I)
    metadata = {'kind': 'static-rendered-frame', 'variant': variant, 'sourceRawSha256': record['sha256'],
                'sourceCapture': record['timestamp'], 'bundleSha256': bundle['sha256'],
                'assetPath': asset['path'], 'menuEntries': len(links), 'addedRussianLabels': len(links) + len(GROUP_LABELS),
                'localLinks': sum(link['path'] is not None for link in links),
                'localSectionLinks':sum(link['path'] is not None and not link.get('recordedRedirect') for link in links),
                'authenticationRequiredLinks':sum(bool(link.get('recordedRedirect',{}).get('authenticationRequired')) for link in links),
                'navigationFallbackLinks':sum('navigationFallback' in link for link in links),
                'unavailableLinks': sum(link['path'] is None for link in links), 'links': links}
    if localized_asset:
        metadata.update(kind='localized-header-image', imageLocalized=True, imageLocalizationBundleSha256=asset['localizationBundleSha256'])
    return updated.encode('utf-8'), metadata, asset


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    for variant in HEADERS:
        for kind in ('swf', 'menu', 'image'):
            parser.add_argument('--' + kind + '-' + variant, type=Path, required=True)
    args = parser.parse_args()
    files = {spec['file']: getattr(args, kind + '_' + variant)
             for variant, item in HEADERS.items() for kind, spec in item.items()}
    result = create_header_bundle(files, args.output)
    print(json.dumps({'status': 'reviewed-official-header-derivation', 'sha256': result['sha256'],
                      'variants': sorted(result['images']), 'actionScriptExecuted': False}))


if __name__ == '__main__':
    main()
