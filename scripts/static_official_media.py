"""Static, dated representations of reviewed official carousel/background data.

Only ordinary HTML/CSS and previously captured original images enter a review.
The optional provenance bundle retains XML, JavaScript-as-data and Flash source;
none of those historical programs is executed or copied into the review.
"""
import argparse
from copy import deepcopy
import json
import posixpath
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

from bs4 import BeautifulSoup
from assemble_wayback import member, file_hash, MAX_RECORD
from import_common import canonical_zip
from static_official_header import PAGE, SCOPE, header_variant, sha

SOURCES = {
    'xml': {'file': 'sources/gr_front.xml', 'url': 'http://pandorasaga.com/banner_pattern/gr_front.xml',
            'capture': '20130507135833', 'bytes': 3106,
            'sha256': '3413cf93b3026948e38d4f1e1e41d80aee5ba8b0a7fa13df6d333e3bc7b7ca5b'},
    'swf': {'file': 'sources/banner.swf', 'url': 'http://pandorasaga.com/banner/banner.swf',
            'capture': '20130501121447', 'bytes': 19776,
            'sha256': '282cebab117afed24c7212bd1f76504acb154157ce4d276cdd201065a522164e'},
    'background': {'file': 'sources/back-img.js', 'url': 'http://pandorasaga.com/js/back-img.js',
                   'capture': '20130501131918', 'bytes': 260,
                   'sha256': '5b246356c57a6fbb44c6403f251b30a21fc0726b7c8f890ff2875ea9ce44e210'},
}
HOME = {'pageId': 'e6a4cbbdffa35cd4be622dbb', 'url': 'http://pandorasaga.com/index.action',
        'capture': '20130501093209', 'sha256': '1a238de918f43988b9af895127fe2ea4dc2daf2ff18b8e70301620d5c6669b64'}
BACKGROUND_URL = 'http://pandorasaga.com/img/index/background_yukie.jpg'
# Original captured image hashes are populated from the reviewed recovery ledger.
# These files remain normal assembly assets, never raster derivatives.
ARTWORK = {BACKGROUND_URL: {'capture': '20130819133600', 'bytes': 333256, 'width': 2048, 'height': 960,
                            'sha256': 'c2de53ac06ca9465f1c7edd8ac513a3eefbc678815fd7f8aa14ee24ff918d4c4'}}
XML_IMAGES = ('667', '664', '662', '663', '408', '404', '432', '539', '655', '349', '639')
XML_LINKS = ('https://pandorasaga.com/top/information_detail.action?id=6727',
             'https://pandorasaga.com/top/information_detail.action?id=6751',
             'http://pandorasaga.com/sp/5th-update/index_04a.html',
             'https://pandorasaga.com/top/information_detail.action?id=6736',
             'https://pandorasaga.com/top/information_detail.action?id=6737',
             'https://pandorasaga.com/top/information_detail.action?id=6733',
             'https://pandorasaga.com/top/information_detail.action?id=6734',
             'https://pandorasaga.com/top/information_detail.action?id=6672',
             'https://pandorasaga.com/top/information_detail.action?id=6673',
             'https://pandorasaga.com/top/information_detail.action?id=4161',
             'https://pandorasaga.com/top/information_detail.action?id=6596')
CAPTION = 'Изображения карусели не найдены в доступных снимках. Лента: 7 мая 2013 года'
MEDIA_CSS = '''
.header:has(.archive-official-background-note){position:relative;overflow:visible}
.archive-official-background-note{position:absolute;top:318px;right:104px;z-index:25;max-width:660px;padding:2px 6px;border-radius:2px;background:#1a302fe8;color:#f8eaca;font:10px/1.3 Arial,sans-serif;white-space:nowrap}
.archive-official-carousel-missing{width:495px;box-sizing:border-box;margin:0 0 5px;padding:5px 8px;border:1px dotted #8f7a4b;background:#f2e6c6;color:#4b402a;font:11px/1.35 Arial,sans-serif}
.archive-official-carousel-placeholder{display:block;width:495px;height:190px;max-width:100%;margin:0;border:0}
html[data-reader-readable] .archive-official-background-note{position:static!important;display:block!important;max-width:100%!important;margin:5px 0;padding:3px 6px;white-space:normal!important;font:12px/1.4 Arial,sans-serif!important}
html[data-reader-readable] .archive-official-carousel-missing{width:100%!important;font:13px/1.45 Arial,sans-serif!important}
'''.strip()


def manifest():
    return {'version': 1, 'status': 'reviewed-official-media-data', 'scriptsExecuted': False,
            'sources': deepcopy(SOURCES), 'artwork': deepcopy(ARTWORK),
            'carouselMeaning': 'The source XML lists eleven entries; unavailable artwork is not substituted or played.'}


def parse_carousel(raw):
    root = ET.fromstring(raw)
    if root.tag != 'item' or root.attrib != {'width': '495', 'height': '190', 'time': '20130505193755'} or len(root) != 11:
        raise ValueError('Unreviewed official carousel XML')
    result = []
    fields = {'image', 'link', 'disp_type', 'stop_time', 'start_time', 'end_time', 'target', 'width', 'height'}
    for i, element in enumerate(root):
        row = dict(element.attrib)
        if (element.tag != 'bnr' or len(element) or set(row) != fields or
            row['image'] != 'http://pandorasaga.com/img/banner_img/' + XML_IMAGES[i] + '.jpg' or
            row['link'] != XML_LINKS[i] or row['width'] != '495' or row['height'] != '190' or
            row['disp_type'] != 'clipping' or row['target'] != '_blank' or
            row['stop_time'] != ('7' if i == 0 else '5') or
            any(not re.fullmatch(r'20\d\d-\d\d-\d\d \d\d:\d\d', row[k]) for k in ('start_time', 'end_time'))):
            raise ValueError('Unreviewed official carousel entry')
        result.append(row)
    return result


def load_media_bundle(path):
    with ZipFile(path) as z:
        expected = {'manifest.json'} | {spec['file'] for spec in SOURCES.values()}
        if set(z.namelist()) != expected or len(z.namelist()) != len(expected):
            raise ValueError('Unexpected official media bundle inventory')
        if json.loads(member(z, 'manifest.json', MAX_RECORD)) != manifest():
            raise ValueError('Unreviewed official media provenance')
        data = {}
        for kind, spec in SOURCES.items():
            raw = member(z, spec['file'], MAX_RECORD)
            if len(raw) != spec['bytes'] or sha(raw) != spec['sha256']:
                raise ValueError('Official media source hash mismatch')
            data[kind] = raw
    # This is literal data inspection, never JavaScript evaluation. The exact
    # reviewed program chooses randomly among three identical image values.
    script = data['background'].decode('utf-8-sig').replace('\r\n', '\n').strip()
    expected_script = ('bgc = new Array();\n' + ''.join('bgc[' + str(i) + '] = "url(/img/index/background_yukie.jpg)";\n' for i in range(3)) +
                       'n = Math.floor(Math.random()*bgc.length);\ndocument.body.style.backgroundImage = bgc[n]')
    if script != expected_script:
        raise ValueError('Unreviewed background program data')
    return {'sha256': file_hash(path), 'entries': parse_carousel(data['xml'])}


def create_media_bundle(files, output):
    if output.exists() or set(files) != {spec['file'] for spec in SOURCES.values()}:
        raise ValueError('Use complete media sources and a new output')
    with TemporaryDirectory(prefix='static-official-media-') as td:
        raw_zip, canonical = Path(td) / 'bundle.zip', Path(td) / 'canonical.zip'
        with ZipFile(raw_zip, 'w', ZIP_DEFLATED) as z:
            z.writestr('manifest.json', json.dumps(manifest(), ensure_ascii=False, indent=2))
            for name in sorted(files):
                z.writestr(name, Path(files[name]).read_bytes())
        load_media_bundle(raw_zip)
        canonical_zip(raw_zip, canonical)
        with output.open('xb') as f:
            f.write(canonical.read_bytes())
    return load_media_bundle(output)


def source_metadata(kind):
    return {key: value for key, value in SOURCES[kind].items() if key != 'file'}


def image_asset(url, assets_by_url):
    asset = assets_by_url.get(url)
    expected = ARTWORK.get(url)
    if (not asset or not expected or asset.get('sha256') != expected['sha256'] or asset.get('capture') != expected['capture'] or
        not re.fullmatch(r'raw_import/pandorasaga\.com--[0-9a-f]{8}/clean/assets/[0-9a-f]{24}\.jpg', asset.get('path', ''))):
        raise ValueError('Required reviewed original media image is absent or changed: ' + url)
    return dict(asset)


def carousel_source(raw_soup, record, page_path):
    if (Path(page_path).stem != HOME['pageId'] or record.get('actual') != HOME['url'] or
        record.get('timestamp') != HOME['capture'] or record.get('sha256') != HOME['sha256']):
        return False
    objects = raw_soup.select('.body_shadow .index_main > .info_bn > object#headerCenter')
    if len(objects) != 1:
        return False
    obj = objects[0]
    params = obj.find_all('param', recursive=False)
    values = {p.get('name', '').lower(): p.get('value') for p in params}
    embeds = obj.find_all('embed')
    return ((obj.get('width'), obj.get('height')) == ('495', '190') and len(values) == len(params) and
            values.get('movie') == '/banner/banner.swf' and
            values.get('flashvars') == 'banner_info=http://pandorasaga.com/banner_pattern/gr_front.xml&datetime_url=http://blog.druaga-mmo.com/watch.cgi' and
            len(embeds) == 1 and (embeds[0].get('src'), embeds[0].get('width'), embeds[0].get('height'), embeds[0].get('flashvars')) ==
            ('/banner/banner.swf', '495', '190', 'banner_info=http://pandorasaga.com/banner_pattern/gr_front.xml&datetime_url=https://blog.druaga-mmo.com/watch.cgi'))


def insert_media(data, raw, record, scope, page_path, pages_by_url, assets_by_url, bundle, advertising=None):
    if not bundle or not PAGE.fullmatch(page_path) or header_variant(raw, record, scope) != '2013':
        return data, None
    text = data.decode('utf-8')
    soup, source = BeautifulSoup(text, 'html.parser'), BeautifulSoup(raw.decode('utf-8'), 'html.parser')
    if soup.head is None or soup.select('#archive-official-media-style,.archive-official-carousel-missing,.archive-official-background-note') or len(re.findall(r'</head\s*>', text, flags=re.I)) != 1:
        return data, None
    metadata = {'kind': 'static-html-from-archived-data', 'bundleSha256': bundle['sha256'],
                'sourceRawSha256': record['sha256'], 'sourceCapture': record['timestamp']}
    css = []
    scripts = source.select('script[src="/js/back-img.js"]')
    if len(scripts) == 1 and urljoin(record['actual'], scripts[0]['src']) == SOURCES['background']['url']:
        asset = image_asset(BACKGROUND_URL, assets_by_url)
        headers = soup.select('.header')
        if len(headers) != 1 or headers[0].name != 'div' or text.count(str(headers[0])) != 1:
            raise ValueError('Background provenance cannot be placed beside the verified header')
        header_text = str(headers[0])
        note = soup.new_tag('small', attrs={'class': 'archive-official-background-note'})
        stamp = record['timestamp']
        page_date = stamp[6:8] + '.' + stamp[4:6] + '.' + stamp[:4]
        note.string = 'Фон: 19.08.2013 · страница: ' + page_date
        note['title'] = ('Снимок страницы: ' + page_date + '. Снимок изображения фона: 19.08.2013. '
                         'Адрес изображения указан в скрипте от 01.05.2013; совпадение изображения на дату страницы не подтверждено.')
        offset = text.index(header_text) + header_text.rfind('</div>')
        text = text[:offset] + str(note) + text[offset:]
        css.append('body{background-image:url("' + posixpath.relpath(asset['path'], posixpath.dirname(page_path)) + '")!important}')
        css.append(MEDIA_CSS)
        metadata['background'] = {'kind': 'deterministic-static-background', 'scriptSource': source_metadata('background'),
                                  'image': asset, 'sourcePageCapture': record['timestamp'], 'pixelIdentityAtPageDateEstablished': False}
    if carousel_source(source, record, page_path):
        parents = soup.select('.body_shadow .index_main > .info_bn')
        if len(parents) != 1:
            raise ValueError('Reviewed carousel container missing')
        parent = parents[0]
        placeholders = parent.find_all('span', class_='archive-inactive', recursive=False)
        if len(placeholders) != 1 or placeholders[0].get_text() != '[Исторический активный блок отключён]':
            raise ValueError('Reviewed carousel placeholder changed')
        parent_text, placeholder_text = str(parent), str(placeholders[0])
        if text.count(parent_text) != 1 or parent_text.count(placeholder_text) != 1:
            raise ValueError('Carousel cannot be inserted without changing surrounding bytes')
        notice = soup.new_tag('p', attrs={'class': 'archive-official-carousel-missing'})
        notice.string = CAPTION
        notice['title'] = 'В сохранённом XML перечислено 11 баннеров; их изображения недоступны. Пустая рамка и элементы управления из SWF не заменяют утраченную графику.'
        replacement = str(notice)
        placeholder_asset = None
        if advertising and not any(entry['image'] in assets_by_url for entry in bundle['entries']):
            if (advertising.get('kind') != 'editorial-ad-placeholder' or
                (advertising.get('width'), advertising.get('height')) != (495, 190) or
                not re.fullmatch(r'raw_import/pandorasaga\.com--[0-9a-f]{8}/clean/assets/[0-9a-f]{24}\.png', advertising.get('path', ''))):
                raise ValueError('Unverified advertising placeholder descriptor')
            image = soup.new_tag('img', attrs={'class': 'archive-official-carousel-placeholder',
                'src': posixpath.relpath(advertising['path'], posixpath.dirname(page_path)),
                'width': '495', 'height': '190',
                'alt': 'Здесь была реклама. Мимик съел бюджет. Архивная заглушка.',
                'title': 'Современная шуточная заглушка для утраченного рекламного блока; оригинальные баннеры не заменены.'})
            replacement = str(image) + replacement
            placeholder_asset = dict(advertising)
        offset = text.index(parent_text) + parent_text.index(placeholder_text)
        text = text[:offset] + replacement + text[offset + len(placeholder_text):]
        metadata['carousel'] = {'kind': 'unavailable-archived-carousel', 'xmlSource': source_metadata('xml'), 'flashSource': source_metadata('swf'),
                                'caption': str(notice.string), 'scheduleSimulated': False,
                                'listedEntries': len(bundle['entries']), 'retainedArtwork': 0,
                                'localLinks': 0, 'omittedOriginalLinks': len(bundle['entries']),
                                'fragments': {'links': 0, 'targets': 0, 'missing': 0}}
        if placeholder_asset:
            metadata['carousel'].update(placeholderArtwork=placeholder_asset, placeholderImages=1)
        if MEDIA_CSS not in css:
            css.append(MEDIA_CSS)
    if not css:
        return data, None
    style = soup.new_tag('style', id='archive-official-media-style')
    style.string = '\n'.join(css)
    output = re.sub(r'</head\s*>', lambda match: str(style) + match[0], text, count=1, flags=re.I).encode('utf-8')
    metadata['addedRussianLabels'] = int('background' in metadata) + int('carousel' in metadata)
    return output, metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    for kind in SOURCES:
        parser.add_argument('--' + kind, type=Path, required=True)
    args = parser.parse_args()
    result = create_media_bundle({spec['file']: getattr(args, kind) for kind, spec in SOURCES.items()}, args.output)
    print(json.dumps({'status': 'reviewed-official-media-data', 'sha256': result['sha256'], 'entries': len(result['entries']), 'scriptsExecuted': False}))


if __name__ == '__main__':
    main()
