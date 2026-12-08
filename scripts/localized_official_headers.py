"""Authenticated Russian lettering for pinned, statically rendered headers.

The original SWF, menu and renderer evidence remain in a nested verified source
bundle. Generated pixels may replace only reviewed lettering rectangles. This
is a separate derivative kind: it never masquerades as an archived PNG.
"""
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

import static_official_header as header
from assemble_wayback import MAX_RECORD, MAX_TOTAL, file_hash, member
from import_common import canonical_zip
from localized_official_images import (_keys, _file, _image, _generation,
    _checked_pixels, _rectangles, json_bytes, sha, generation_metadata, SAFE_FILE,
    NATIVE_METHOD, _native_generation)

STATUS = 'reviewed-official-header-localization'
KIND = 'localized-header-image'


def load_localized_headers(path, source_bundle=None):
    path = Path(path)
    with ZipFile(path) as archive:
        infos = archive.infolist()
        if (len(infos) != len({i.filename for i in infos}) or not 1 <= len(infos) <= 32
                or any(i.file_size > MAX_RECORD for i in infos)
                or sum(i.file_size for i in infos) > MAX_TOTAL
                or any(i.filename != 'manifest.json' and not SAFE_FILE.fullmatch(i.filename) for i in infos)):
            raise ValueError('Unsafe localized header bundle inventory')
        files = {i.filename: member(archive, i.filename, MAX_RECORD) for i in infos}
    manifest = json.loads(files.get('manifest.json', b''))
    _keys(manifest, ('version', 'status', 'sourceHeaderBundle', 'headers'))
    if (type(manifest['version']) is not int or manifest['version'] != 1 or manifest['status'] != STATUS
            or files['manifest.json'] != json_bytes(manifest)
            or not isinstance(manifest['headers'], list) or not 1 <= len(manifest['headers']) <= len(header.HEADERS)):
        raise ValueError('Invalid localized header manifest')
    expected = {'manifest.json'}
    source = manifest['sourceHeaderBundle']
    _keys(source, ('file', 'sha256', 'bytes'))
    source_bytes = _file(source, files, expected, 'sources')
    with TemporaryDirectory(prefix='localized-header-source-') as td:
        original_zip = Path(td) / 'source.zip'
        original_zip.write_bytes(source_bytes)
        originals = header.load_header_bundle(original_zip)
        canonical = Path(td) / 'canonical.zip'
        canonical_zip(path, canonical)
        if file_hash(canonical) != file_hash(path):
            raise ValueError('Localized header bundle is not canonical')
    if source_bundle is not None and originals['sha256'] != source_bundle['sha256']:
        raise ValueError('Localized header belongs to another rendered source bundle')
    entries = {}; checks = {}
    for item in manifest['headers']:
        _keys(item, ('variant', 'kind', 'original', 'localized', 'allowedTextRectangles',
                     'translations', 'reviewed', 'generation'))
        variant = item['variant']
        if variant not in header.HEADERS or variant in entries or item['kind'] != KIND or item['reviewed'] is not True:
            raise ValueError('Unknown, duplicate or unreviewed localized header')
        original, localized = item['original'], item['localized']
        before = _image(original, files, expected, 'originals')
        pin = header.HEADERS[variant]['image']
        if (any(original[k] != pin[k] for k in ('sha256', 'bytes', 'width', 'height', 'format'))
                or files[original['file']] != originals['images'][variant]):
            raise ValueError('Localized header original differs from its pinned rendered frame')
        after = _image(localized, files, expected, 'localized')
        if localized['format'] != 'PNG' or (localized['width'], localized['height']) != (original['width'], original['height']):
            raise ValueError('Localized header changed canvas dimensions')
        rectangles = item['allowedTextRectangles']
        _rectangles(rectangles, original['width'], original['height'])
        translations = item['translations']
        if not isinstance(translations, list) or not 1 <= len(translations) <= 64:
            raise ValueError('Missing reviewed header translations')
        for translation in translations:
            _keys(translation, ('source', 'ru', 'rectangle'))
            if (not isinstance(translation['source'], str) or not translation['source'].strip()
                    or not isinstance(translation['ru'], str) or not re.search(r'[А-Яа-яЁё]', translation['ru'])
                    or re.search(r'[\u3040-\u30ff\u3400-\u9fff]', translation['ru'])
                    or type(translation['rectangle']) is not int
                    or not 0 <= translation['rectangle'] < len(rectangles)):
                raise ValueError('Invalid reviewed header translation')
        if {t['rectangle'] for t in translations} != set(range(len(rectangles))):
            raise ValueError('Header text rectangle lacks a reviewed translation')
        if item['generation'].get('method') == NATIVE_METHOD:
            _native_generation(item, files, expected)
        else:
            _generation(item['generation'], files, expected, 'imagegen-text-replacement-and-pixel-preservation')
        checks[variant] = _checked_pixels(before, after, original['width'], original['height'], rectangles, item['generation'])
        entries[variant] = item
    if set(files) != expected:
        raise ValueError('Unexpected localized header bundle members')
    return {'sha256': file_hash(path), 'manifest': manifest, 'files': files,
            'headers': entries, 'pixelChecks': checks, 'sourceHeaderBundleSha256': originals['sha256']}


def create_localized_headers(manifest, files, output):
    output = Path(output)
    if output.exists() or 'manifest.json' in files:
        raise ValueError('Use a new localized header output and separate manifest')
    with TemporaryDirectory(prefix='localized-header-build-') as td:
        raw = Path(td) / 'raw.zip'; canonical = Path(td) / 'canonical.zip'
        with ZipFile(raw, 'w', ZIP_DEFLATED) as archive:
            archive.writestr('manifest.json', json_bytes(manifest))
            for name, file in files.items():
                archive.writestr(name, Path(file).read_bytes())
        canonical_zip(raw, canonical)
        load_localized_headers(canonical)
        with output.open('xb') as destination:
            destination.write(canonical.read_bytes())
    return load_localized_headers(output)


def localized_header_asset(prefix, variant, bundle):
    if bundle is None or variant not in bundle['headers']:
        return None
    original = header.derived_asset(prefix, variant)
    item = bundle['headers'][variant]; localized = item['localized']
    path = prefix + 'assets/' + sha((KIND + ':' + bundle['sha256'] + ':' + variant).encode())[:24] + '.png'
    return {'path': path, 'kind': KIND, 'variant': variant,
            **{k: localized[k] for k in ('sha256', 'bytes', 'width', 'height', 'format')},
            'original': original, 'sourceHeaderBundleSha256': bundle['sourceHeaderBundleSha256'],
            'localizationBundleSha256': bundle['sha256'],
            'allowedTextRectangles': item['allowedTextRectangles'],
            'translationsCount': len(item['translations']), 'translationsSha256': sha(json_bytes(item['translations'])),
            'generation': generation_metadata(item['generation']), 'pixelCheck': bundle['pixelChecks'][variant]}


def header_bytes(asset, source_bundle, localized_bundle):
    if asset['kind'] == KIND:
        item = localized_bundle['headers'][asset['variant']]
        return localized_bundle['files'][item['localized']['file']]
    return source_bundle['images'][asset['variant']]


def validate_localized_header_asset(record, data, bundle):
    prefix = record.get('path', '').split('/assets/', 1)[0] + '/'
    expected = localized_header_asset(prefix, record.get('variant'), bundle)
    if expected is None or record != expected or data != header_bytes(record, None, bundle):
        raise ValueError('Header derivative differs from its verified localization bundle')
