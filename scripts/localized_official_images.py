"""Verify private, reviewed text-only derivatives of archived official images.

This module never edits pixels or runs historical code. Original image bytes,
the generated intermediate, the generation prompt and reviewed translations
travel together in a canonical ZIP intended for encrypted retention. The
review builder receives only derivatives whose unchanged RGBA pixels have
been checked against the exact retained original.
"""
import argparse
import hashlib
import html
import io
import json
import posixpath
import re
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

from assemble_wayback import MAX_RECORD, MAX_TOTAL, file_hash, member
from import_common import CSS_IMPORT, CSS_URL, canonical_zip
from static_official_media import SOURCES, parse_carousel
from official_image_terms import validate_image_terms

SCOPE = 'pandorasaga.com/'
PREFIX = re.compile(r'raw_import/pandorasaga\.com--[0-9a-f]{8}/clean/')
SAFE_FILE = re.compile(r'(?:originals|localized|generated|prompts|advertising|sources)/[a-zA-Z0-9][a-zA-Z0-9._-]{0,159}')
IDENTIFIER = re.compile(r'[a-z0-9][a-z0-9-]{0,63}')
SHA = re.compile(r'[0-9a-f]{64}')
FORMATS = {'PNG': ('.png',), 'GIF': ('.gif',), 'JPEG': ('.jpg', '.jpeg'), 'WEBP': ('.webp',)}
MAX_PIXELS = 20_000_000
STATUS = 'reviewed-official-image-localization'
LOCALIZED_KIND = 'localized-image'
IMAGEGEN_METHOD = 'imagegen-text-replacement-and-pixel-preservation'
NATIVE_METHOD = 'native-raster-text-replacement-and-pixel-preservation'
ADVERTISING_KIND = 'editorial-ad-placeholder'
CSS_KIND = 'localized-official-css'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode('utf-8')


def _keys(value, required, optional=()):
    if not isinstance(value, dict) or set(value) - set(required) - set(optional) or set(required) - set(value):
        raise ValueError('Invalid official image manifest fields')


def _number(value, minimum=1, maximum=MAX_RECORD):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError('Invalid official image manifest number')


def _identity(identity):
    _keys(identity, ('url', 'capture'))
    address, capture = identity['url'], identity['capture']
    if not isinstance(address, str) or any(ord(c) < 33 for c in address):
        raise ValueError('Invalid original image URL')
    parts = urlsplit(address)
    if parts.scheme not in ('http', 'https') or parts.netloc != 'pandorasaga.com' or parts.fragment or not parts.path.startswith('/'):
        raise ValueError('Original image is outside the official host')
    if not isinstance(capture, str) or not re.fullmatch(r'\d{14}', capture):
        raise ValueError('Invalid original image capture')
    datetime.strptime(capture, '%Y%m%d%H%M%S')


def _file(spec, files, expected, folder=None):
    name = spec.get('file', '')
    if not isinstance(name, str) or not SAFE_FILE.fullmatch(name) or (folder and not name.startswith(folder + '/')):
        raise ValueError('Unsafe official image bundle path')
    if not isinstance(spec.get('sha256'), str) or not SHA.fullmatch(spec['sha256']):
        raise ValueError('Invalid official image file hash')
    _number(spec.get('bytes'))
    if name not in files:
        raise ValueError('Missing official image bundle member: ' + name)
    data = files[name]
    if len(data) != spec['bytes'] or sha(data) != spec['sha256']:
        raise ValueError('Official image bundle file hash mismatch: ' + name)
    expected.add(name)
    return data


def decode_rgba(data, spec):
    """Inspect one static image, without modifying or saving it."""
    from PIL import Image
    fmt = spec.get('format')
    if fmt not in FORMATS:
        raise ValueError('Unsupported official image format')
    _number(spec.get('width'), maximum=MAX_PIXELS)
    _number(spec.get('height'), maximum=MAX_PIXELS)
    if spec['width'] * spec['height'] > MAX_PIXELS:
        raise ValueError('Official image decoded pixel limit')
    if 'file' in spec and Path(spec['file']).suffix.lower() not in FORMATS[fmt]:
        raise ValueError('Official image filename/format mismatch')
    with Image.open(io.BytesIO(data)) as image:
        if image.format != fmt or image.size != (spec['width'], spec['height']) or getattr(image, 'n_frames', 1) != 1:
            raise ValueError('Official image format, dimensions or frame count mismatch')
        image.verify()
    with Image.open(io.BytesIO(data)) as image:
        image.load()
        return image.convert('RGBA').tobytes()


def _image(spec, files, expected, folder, extra=(), optional=()):
    _keys(spec, ('file', 'sha256', 'bytes', 'width', 'height', 'format', *extra), optional)
    data = _file(spec, files, expected, folder)
    return decode_rgba(data, spec)


def _rectangles(rectangles, width, height):
    if not isinstance(rectangles, list) or not 1 <= len(rectangles) <= 128:
        raise ValueError('Missing or excessive allowed text rectangles')
    for rectangle in rectangles:
        if (not isinstance(rectangle, list) or len(rectangle) != 4 or any(type(v) is not int for v in rectangle)
                or not (0 <= rectangle[0] < rectangle[2] <= width and 0 <= rectangle[1] < rectangle[3] <= height)):
            raise ValueError('Invalid allowed text rectangle')


def compare_pixels(original, localized, width, height, rectangles):
    """Check every RGBA byte outside the union of half-open text rectangles."""
    _rectangles(rectangles, width, height)
    if len(original) != width * height * 4 or len(localized) != len(original):
        raise ValueError('RGBA buffer size mismatch')
    masked = changed = 0
    for y in range(height):
        intervals = sorted((left, right) for left, top, right, bottom in rectangles if top <= y < bottom)
        merged = []
        for left, right in intervals:
            if merged and left <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(right, merged[-1][1]))
            else:
                merged.append((left, right))
        cursor = 0
        for left, right in [*merged, (width, width)]:
            start, end = 4 * (y * width + cursor), 4 * (y * width + left)
            if original[start:end] != localized[start:end]:
                raise ValueError('Localized image changed RGBA pixels outside allowed text rectangles')
            masked += right - left
            changed += sum(original[i:i + 4] != localized[i:i + 4] for i in range(4 * (y * width + left), 4 * (y * width + right), 4))
            cursor = right
    if masked >= width * height:
        raise ValueError('A text-only derivative must retain pixels outside its text rectangles')
    if changed == 0:
        raise ValueError('Localized image has no changed text pixels')
    return {'maskedPixels': masked, 'outsidePixels': width * height - masked,
            'changedTextPixels': changed, 'outsideChangedPixels': 0, 'outsideAlphaChangedPixels': 0}


def _checked_pixels(original, localized, width, height, rectangles, generation):
    check = compare_pixels(original, localized, width, height, rectangles)
    if generation.get('method') == NATIVE_METHOD and original[3::4] != localized[3::4]:
        raise ValueError('Native raster edits must preserve all original alpha values')
    descriptor = generation.get('pixelPreservation')
    if descriptor and 'targetRectangle' in descriptor:
        target = descriptor['targetRectangle']
        _rectangles([target], width, height)
        if rectangles != [target]:
            raise ValueError('Generated crop target must match the one reviewed text rectangle')
    if descriptor and 'textRegions' in descriptor:
        targets = [region['targetRectangle'] for region in descriptor['textRegions']]
        _rectangles(targets, width, height)
        if targets != rectangles:
            raise ValueError('Generated text regions must match every reviewed native text rectangle')
    if descriptor and descriptor['alpha'] == 'original' and original[3::4] != localized[3::4]:
        raise ValueError('Pixel preservation descriptor requires all original alpha values')
    if descriptor and descriptor['alpha'] == 'generated-inside-text-mask':
        # compare_pixels has already proved that every outside RGBA byte is
        # unchanged, so any differing alpha byte belongs to the reviewed mask.
        check['insideAlphaChangedPixels'] = sum(a != b for a, b in zip(original[3::4], localized[3::4]))
    return check


def _generation(generation, files, expected, method):
    _keys(generation, ('image', 'prompt', 'method'), ('promptStatus', 'pixelPreservation'))
    if generation['method'] != method:
        raise ValueError('Unreviewed official image generation method')
    if generation.get('promptStatus', 'exact-request') not in ('exact-request', 'reconstructed-brief'):
        raise ValueError('Invalid image generation prompt provenance')
    _image(generation['image'], files, expected, 'generated')
    _keys(generation['prompt'], ('file', 'sha256', 'bytes'))
    prompt = _file(generation['prompt'], files, expected, 'prompts')
    if len(prompt) > 100_000 or not prompt.decode('utf-8').strip():
        raise ValueError('Invalid image generation prompt')
    if 'pixelPreservation' in generation:
        _pixel_preservation(generation['pixelPreservation'], generation['image'])
        if 'targetRectangle' in generation['pixelPreservation'] and method != 'imagegen-text-replacement-and-pixel-preservation':
            raise ValueError('Generated crop target is only valid for a localized text mask')


def _native_generation(item, files, expected):
    """Accept only exact native-size, source-bound reviewed raster derivatives.

    This is not an ImageGen generation. The private recipe documents the edit;
    independent pixel checks still protect the original and the alpha channel.
    """
    generation = item['generation']
    _keys(generation, ('image', 'prompt', 'method', 'promptStatus'))
    if generation['method'] != NATIVE_METHOD or generation['promptStatus'] != 'native-recipe':
        raise ValueError('Invalid native raster provenance')
    _image(generation['image'], files, expected, 'generated')
    if any(generation['image'][k] != item['localized'][k] for k in ('sha256', 'bytes', 'width', 'height', 'format')):
        raise ValueError('Native prepared raster differs from localized image')
    _keys(generation['prompt'], ('file', 'sha256', 'bytes'))
    prompt = _file(generation['prompt'], files, expected, 'prompts')
    if len(prompt) > 100_000:
        raise ValueError('Native recipe is oversized')
    recipe = json.loads(prompt.decode('utf-8'))
    _keys(recipe, ('version', 'method', 'originalSha256', 'localizedSha256', 'rectangles', 'translations', 'renderer'))
    if (type(recipe['version']) is not int or recipe['version'] != 1 or recipe['method'] != NATIVE_METHOD
            or recipe['originalSha256'] != item['original']['sha256'] or recipe['localizedSha256'] != item['localized']['sha256']
            or recipe['rectangles'] != item['allowedTextRectangles'] or recipe['translations'] != item['translations']
            or not isinstance(recipe['renderer'], dict) or not recipe['renderer']):
        raise ValueError('Native recipe does not bind the exact source, output and text regions')


def _pixel_preservation(descriptor, image=None):
    _keys(descriptor, ('tool', 'version', 'resizeKernel', 'crop', 'copyChannels', 'alpha', 'sourceDecoder'),
          ('edgeFeatherPixels', 'targetRectangle', 'textRegions'))
    if (descriptor['tool'] != 'sharp' or descriptor['resizeKernel'] != 'lanczos3'
            or (descriptor['copyChannels'], descriptor['alpha']) not in (
                ('rgb', 'original'), ('rgba', 'generated-inside-text-mask'))
            or descriptor['sourceDecoder'] != 'pillow-rgba'
            or not isinstance(descriptor['version'], str) or not re.fullmatch(r'[0-9][0-9a-zA-Z.+-]{0,63}', descriptor['version'])):
        raise ValueError('Invalid pixel preservation descriptor')
    feather = descriptor.get('edgeFeatherPixels', 0)
    if type(feather) is not int or not 0 <= feather <= 4:
        raise ValueError('Invalid pixel preservation edge feather')
    if descriptor['copyChannels'] == 'rgba' and feather:
        raise ValueError('RGBA text-mask mode does not support edge feather')
    if 'targetRectangle' in descriptor:
        target = descriptor['targetRectangle']
        if (not isinstance(target, list) or len(target) != 4 or any(type(v) is not int for v in target)
                or not (0 <= target[0] < target[2] <= MAX_PIXELS and 0 <= target[1] < target[3] <= MAX_PIXELS)):
            raise ValueError('Invalid generated crop target rectangle')
    if 'textRegions' in descriptor:
        regions = descriptor['textRegions']
        if (descriptor['crop'] is not None or 'targetRectangle' in descriptor
                or not isinstance(regions, list) or not 1 <= len(regions) <= 128):
            raise ValueError('Invalid generated text region mapping')
        targets = []
        for region in regions:
            _keys(region, ('sourceRectangle', 'targetRectangle'))
            _rectangles([region['sourceRectangle']], image['width'] if image else MAX_PIXELS, image['height'] if image else MAX_PIXELS)
            _rectangles([region['targetRectangle']], MAX_PIXELS, MAX_PIXELS)
            targets.append(tuple(region['targetRectangle']))
        if len(set(targets)) != len(targets):
            raise ValueError('Duplicate generated target rectangle')
    crop = descriptor['crop']
    if crop is not None:
        if (not isinstance(crop, list) or len(crop) != 4 or any(type(v) is not int for v in crop)
                or crop[0] < 0 or crop[1] < 0 or crop[2] <= 0 or crop[3] <= 0
                or image and (crop[0] + crop[2] > image['width'] or crop[1] + crop[3] > image['height'])):
            raise ValueError('Invalid generated image crop')


def validate_manifest(manifest, files):
    """Validate byte provenance and pixel protection for every supplied image."""
    _keys(manifest, ('version', 'status', 'images', 'advertising'))
    if type(manifest['version']) is not int or manifest['version'] != 1 or manifest['status'] != STATUS or not isinstance(manifest['images'], list):
        raise ValueError('Invalid official image bundle manifest')
    if not 0 <= len(manifest['images']) <= 256 or not manifest['images'] and manifest['advertising'] is None:
        raise ValueError('Empty or oversized official image bundle')
    expected = {'manifest.json'}; ids = set(); hashes = set(); checks = {}
    for item in manifest['images']:
        _keys(item, ('id', 'kind', 'original', 'localized', 'allowedTextRectangles', 'translations', 'reviewed', 'generation'))
        identifier = item['id']
        if not isinstance(identifier, str) or not IDENTIFIER.fullmatch(identifier) or identifier in ids:
            raise ValueError('Invalid or duplicate localized image ID')
        ids.add(identifier)
        if item['kind'] != LOCALIZED_KIND or item['reviewed'] is not True:
            raise ValueError('Unreviewed localized image')
        original, localized = item['original'], item['localized']
        before = _image(original, files, expected, 'originals', ('url', 'capture'), ('identities',))
        _identity({k: original[k] for k in ('url', 'capture')})
        identities = original.get('identities', [{k: original[k] for k in ('url', 'capture')}])
        if not isinstance(identities, list) or not 1 <= len(identities) <= 128 or identities[0] != {k: original[k] for k in ('url', 'capture')}:
            raise ValueError('Invalid original image identity list')
        for identity in identities:
            _identity(identity)
        if len({(i['url'], i['capture']) for i in identities}) != len(identities):
            raise ValueError('Duplicate original image identity')
        if original['sha256'] in hashes:
            raise ValueError('Duplicate original image SHA; use explicit identities on one image')
        hashes.add(original['sha256'])
        after = _image(localized, files, expected, 'localized')
        if localized['format'] != 'PNG' or (localized['width'], localized['height']) != (original['width'], original['height']):
            raise ValueError('Localized PNG dimensions differ from original')
        rectangles = item['allowedTextRectangles']
        _rectangles(rectangles, original['width'], original['height'])
        translations = item['translations']
        if not isinstance(translations, list) or not 1 <= len(translations) <= 256:
            raise ValueError('Missing reviewed image translations')
        for translation in translations:
            if isinstance(translation, dict) and 'ja' in translation:
                _keys(translation, ('ja', 'ru', 'rectangle'))
                source = translation['ja']
                valid_source = isinstance(source, str) and re.search(r'[\u3040-\u30ff\u3400-\u9fff]', source)
            else:
                _keys(translation, ('source', 'sourceLanguage', 'ru', 'rectangle'))
                source = translation['source']
                valid_source = (translation['sourceLanguage'] == 'en' and isinstance(source, str)
                                and re.fullmatch(r'[\x20-\x7e]+', source) and re.search(r'[A-Za-z]', source))
            if (not valid_source or not isinstance(translation['ru'], str)
                    or not re.search(r'[А-Яа-яЁё]', translation['ru'])
                    or max(len(source), len(translation['ru'])) > 4096):
                raise ValueError('Invalid reviewed source/Russian image strings')
            _number(translation['rectangle'], 0, len(rectangles) - 1)
        if {t['rectangle'] for t in translations} != set(range(len(rectangles))):
            raise ValueError('Allowed text rectangle has no reviewed translation')
        validate_image_terms(item)
        if item['generation'].get('method') == NATIVE_METHOD:
            _native_generation(item, files, expected)
        else:
            _generation(item['generation'], files, expected, IMAGEGEN_METHOD)
        checks[identifier] = _checked_pixels(before, after, original['width'], original['height'], rectangles, item['generation'])
    ad = manifest['advertising']
    if ad is not None:
        _keys(ad, ('id', 'kind', 'image', 'reviewed', 'generation', 'lineage'))
        if ad['id'] != 'missing-carousel-ad' or ad['kind'] != ADVERTISING_KIND or ad['reviewed'] is not True:
            raise ValueError('Unreviewed advertising placeholder')
        _image(ad['image'], files, expected, 'advertising')
        if (ad['image']['format'], ad['image']['width'], ad['image']['height']) != ('PNG', 495, 190):
            raise ValueError('Advertising placeholder must be a static 495 by 190 PNG')
        _keys(ad['lineage'], ('xml', 'swf', 'missingArtwork'))
        if ad['lineage'] != {'xml': SOURCES['xml'], 'swf': SOURCES['swf'], 'missingArtwork': 11}:
            raise ValueError('Advertising placeholder has unpinned carousel lineage')
        for kind in ('xml', 'swf'):
            _file(ad['lineage'][kind], files, expected, 'sources')
        if len(parse_carousel(files[SOURCES['xml']['file']])) != 11:
            raise ValueError('Advertising carousel source inventory differs')
        _generation(ad['generation'], files, expected, 'imagegen-editorial-ad-placeholder')
    if set(files) != expected or sum(map(len, files.values())) > MAX_TOTAL:
        raise ValueError('Unexpected or oversized official image bundle inventory')
    return checks


def load_image_bundle(path):
    """Load only an exact canonical ZIP whose complete inventory verifies."""
    path = Path(path)
    with ZipFile(path) as archive:
        infos = archive.infolist()
        if (len(infos) != len({i.filename for i in infos}) or not 1 <= len(infos) <= 1500
                or any(i.file_size > MAX_RECORD for i in infos) or sum(i.file_size for i in infos) > MAX_TOTAL):
            raise ValueError('Unsafe official image ZIP inventory')
        if any(i.filename != 'manifest.json' and not SAFE_FILE.fullmatch(i.filename) for i in infos):
            raise ValueError('Unsafe official image ZIP path')
        files = {i.filename: member(archive, i.filename, MAX_RECORD) for i in infos}
    manifest = json.loads(files.get('manifest.json', b''))
    if files['manifest.json'] != json_bytes(manifest):
        raise ValueError('Official image JSON must use canonical serialization')
    checks = validate_manifest(manifest, files)
    with TemporaryDirectory(prefix='official-image-canonical-') as td:
        canonical = Path(td) / 'canonical.zip'
        canonical_zip(path, canonical)
        if file_hash(canonical) != file_hash(path):
            raise ValueError('Official image ZIP is not canonical')
    return {'sha256': file_hash(path), 'manifest': manifest, 'files': files,
            'images': manifest['images'], 'advertising': manifest['advertising'], 'pixelChecks': checks}


def create_image_bundle(manifest, files, output):
    """Create and verify a canonical bundle from exact files, never editing them."""
    output = Path(output)
    if output.exists():
        raise ValueError('Use a new official image bundle output')
    data = {name: Path(path).read_bytes() for name, path in files.items()}
    if 'manifest.json' in data:
        raise ValueError('The bundle creator serializes manifest.json itself')
    data['manifest.json'] = json_bytes(manifest)
    validate_manifest(manifest, data)
    with TemporaryDirectory(prefix='official-image-bundle-') as td:
        temp, canonical = Path(td) / 'input.zip', Path(td) / 'canonical.zip'
        with ZipFile(temp, 'w', ZIP_DEFLATED) as archive:
            for name, value in data.items():
                archive.writestr(name, value)
        canonical_zip(temp, canonical)
        load_image_bundle(canonical)
        with output.open('xb') as destination:
            destination.write(canonical.read_bytes())
    return load_image_bundle(output)


def generation_metadata(generation):
    metadata = {'method': generation['method'], 'imageSha256': generation['image']['sha256'],
            'imageBytes': generation['image']['bytes'], 'promptSha256': generation['prompt']['sha256'],
            'promptBytes': generation['prompt']['bytes'], 'promptStatus': generation.get('promptStatus', 'exact-request')}
    if 'pixelPreservation' in generation:
        metadata['pixelPreservation'] = generation['pixelPreservation']
    return metadata


def advertising_asset(prefix, bundle):
    """Prepare the optional ad descriptor; insertion still needs exact raw DOM."""
    if not bundle or bundle['advertising'] is None:
        return None
    if not PREFIX.fullmatch(prefix):
        raise ValueError('Advertising placeholder outside official scope')
    item = bundle['advertising']; image = item['image']
    return {'path': prefix + 'assets/' + sha(('official-ad:' + bundle['sha256'] + ':' + item['id']).encode())[:24] + '.png',
            'id': item['id'], 'kind': ADVERTISING_KIND, 'bundleSha256': bundle['sha256'],
            **{k: image[k] for k in ('sha256', 'bytes', 'width', 'height', 'format')},
            'lineage': item['lineage'], 'generation': generation_metadata(item['generation'])}


def _derived_path(prefix, bundle_sha, identifier, kind, extension):
    if not PREFIX.fullmatch(prefix) or not SHA.fullmatch(bundle_sha):
        raise ValueError('Invalid official derivative namespace')
    return prefix + 'assets/' + sha((kind + ':' + bundle_sha + ':' + identifier).encode())[:24] + extension


def localized_asset(prefix, item, bundle, sources):
    original, localized = item['original'], item['localized']
    return {'path': _derived_path(prefix, bundle['sha256'], item['id'], LOCALIZED_KIND, '.png'),
            'id': item['id'], 'kind': LOCALIZED_KIND, 'bundleSha256': bundle['sha256'],
            **{k: localized[k] for k in ('sha256', 'bytes', 'width', 'height', 'format')},
            'original': {k: original[k] for k in ('sha256', 'bytes', 'width', 'height', 'format')},
            'sources': sorted(sources, key=lambda source: source['path']),
            'allowedTextRectangles': item['allowedTextRectangles'], 'translationsCount': len(item['translations']),
            'translationsSha256': sha(json_bytes(item['translations'])),
            'generation': generation_metadata(item['generation']), 'pixelCheck': bundle['pixelChecks'][item['id']]}


def _css_spans(text):
    """Find URL tokens/import strings without changing comments or content text."""
    position = 0
    while position < len(text):
        if text.startswith('/*', position):
            end = text.find('*/', position + 2)
            position = len(text) if end < 0 else end + 2
            continue
        if text[position] in ('"', "'"):
            quote = text[position]; position += 1
            while position < len(text):
                if text[position] == '\\':
                    position += 2
                elif text[position] == quote:
                    position += 1; break
                else:
                    position += 1
            continue
        match = CSS_URL.match(text, position) if position == 0 or not re.match(r'[\w-]', text[position - 1]) else None
        if match:
            group = next(i for i in (1, 2, 3) if match[i] is not None)
            yield match.start(group), match.end(group), match[group]
            position = match.end(); continue
        match = CSS_IMPORT.match(text, position)
        if match:
            yield match.start(3), match.end(3), match[3]
            position = match.end(); continue
        position += 1


def _local_target(value, path):
    value = value.strip()
    ref = urlsplit(value)
    if not ref.path or ref.scheme or ref.netloc or ref.path.startswith('/') or '\\' in ref.path:
        return None
    return posixpath.normpath(posixpath.join(posixpath.dirname(path), ref.path))


def _replace_url(value, path, replacements):
    target = _local_target(value, path)
    if target not in replacements:
        return value, None
    ref = urlsplit(value.strip())
    changed = posixpath.relpath(replacements[target], posixpath.dirname(path))
    if ref.query:
        changed += '?' + ref.query
    if ref.fragment:
        changed += '#' + ref.fragment
    return changed, (target, replacements[target])


def rewrite_css(text, path, replacements):
    edits = []; used = []
    for start, end, value in _css_spans(text):
        changed, binding = _replace_url(value, path, replacements)
        if binding:
            edits.append((start, end, changed)); used.append(binding)
    for start, end, changed in reversed(edits):
        text = text[:start] + changed + text[end:]
    return text, used


def prepare_image_derivatives(assembly, bundle):
    """Bind exact source identities and prepare isolated official CSS siblings."""
    plan = {'bundleSha256': bundle['sha256'], 'replacements': {}, 'assets': {}, 'data': {}, 'dependencies': {}}
    by_sha = {item['original']['sha256']: item for item in bundle['images']}
    for name in sorted(assembly.namelist()):
        if not re.fullmatch(r'raw_import/pandorasaga\.com--[0-9a-f]{8}/manifest\.json', name):
            continue
        manifest = json.loads(member(assembly, name, MAX_RECORD))
        if manifest.get('scope') != SCOPE:
            continue
        prefix = name.rsplit('/', 1)[0] + '/clean/'
        clean = json.loads(member(assembly, prefix + 'clean-manifest.json', MAX_RECORD))
        records = {row['clean']: row for row in manifest['records'].values() if row.get('clean')}
        sources = {}; css = {}
        for entry in clean['files']:
            path = prefix + entry['path']; record = records.get(entry['path'], {})
            if re.fullmatch(r'assets/[0-9a-f]{24}\.css', entry['path']):
                data = member(assembly, path, MAX_RECORD)
                if sha(data) != entry['sha256']:
                    raise ValueError('Original CSS hash mismatch during image localization')
                css[path] = data
            item = by_sha.get(entry['sha256'])
            if not item or not re.fullmatch(r'assets/[0-9a-f]{24}\.(?:gif|png|jpe?g|webp)', entry['path']):
                continue
            original = item['original']
            identities = original.get('identities', [{k: original[k] for k in ('url', 'capture')}])
            identity = {'url': entry['url'], 'capture': record.get('timestamp')}
            # Identical bytes alone never establish an unlisted URL/capture.
            if (identity not in identities or record.get('requested') != entry['url']
                    or record.get('status') != 'downloaded' or record.get('format') != 'image'):
                continue
            # Some retained captures record an HTTP request with an HTTPS
            # response. Keep that actual address as evidence; never infer a
            # counterpart URL or bind another capture because its bytes match.
            try:
                _identity({'url': record.get('actual'), 'capture': record.get('timestamp')})
            except ValueError:
                continue
            data = member(assembly, path, MAX_RECORD)
            raw_path = name.rsplit('/', 1)[0] + '/' + record.get('raw', '')
            if (record.get('sha256') != original['sha256'] or len(data) != original['bytes']
                    or sha(data) != original['sha256'] or data != bundle['files'][original['file']]
                    or member(assembly, raw_path, MAX_RECORD) != data):
                raise ValueError('Archived image source differs from localized image binding')
            sources.setdefault(item['id'], []).append({'path': path, **identity, 'actualUrl': record['actual']})
        for item in bundle['images']:
            if item['id'] not in sources:
                continue
            asset = localized_asset(prefix, item, bundle, sources[item['id']])
            path = asset['path']; plan['assets'][path] = asset
            plan['data'][path] = bundle['files'][item['localized']['file']]
            plan['dependencies'][path] = []
            for source in asset['sources']:
                plan['replacements'][source['path']] = path
        # Propagate through @imports, including cycles, before naming siblings.
        css_targets = {path: {_local_target(value, path) for _, _, value in _css_spans(data.decode('utf-8'))}
                       for path, data in css.items()}
        changed = {path for path, targets in css_targets.items() if targets.intersection(plan['replacements'])}
        while True:
            extended = changed | {path for path, targets in css_targets.items() if targets.intersection(changed)}
            if extended == changed:
                break
            changed = extended
        for path in sorted(changed):
            plan['replacements'][path] = _derived_path(prefix, bundle['sha256'], path, CSS_KIND, '.css')
        for original_path in sorted(changed):
            path = plan['replacements'][original_path]
            text, used = rewrite_css(css[original_path].decode('utf-8'), original_path, plan['replacements'])
            data = text.encode('utf-8')
            bindings = [{'originalPath': source, 'derivedPath': target} for source, target in sorted(set(used))]
            plan['assets'][path] = {'path': path, 'kind': CSS_KIND, 'bundleSha256': bundle['sha256'], 'format': 'CSS',
                                   'sha256': sha(data), 'bytes': len(data), 'originalPath': original_path,
                                   'originalSha256': sha(css[original_path]), 'replacements': bindings}
            plan['data'][path] = data
            plan['dependencies'][path] = [row['derivedPath'] for row in bindings]
    return plan


ATTRIBUTE = re.compile(r'''(?P<name>[^\s=<>/]+)(?:\s*=\s*(?:"(?P<double>[^"]*)"|'(?P<single>[^']*)'|(?P<bare>[^\s>]+)))?''')


class _ImageReferences(HTMLParser):
    """Collect byte-local attribute/style edits without DOM serialization."""
    def __init__(self, text, path, replacements):
        super().__init__(convert_charrefs=False)
        self.text = text; self.path = path; self.replacements = replacements
        self.edits = []; self.used = []; self.style_depth = 0
        self.lines = [0] + [match.end() for match in re.finditer('\n', text)]

    def absolute_position(self):
        row, column = self.getpos()
        return self.lines[row - 1] + column

    def handle_starttag(self, tag, attrs):
        if tag.lower() == 'style':
            self.style_depth += 1
        raw = self.get_starttag_text(); offset = self.absolute_position()
        start = re.match(r'<\s*[^\s/>]+', raw).end()
        for attribute in ATTRIBUTE.finditer(raw, start):
            group = next((name for name in ('double', 'single', 'bare') if attribute[name] is not None), None)
            if group is None:
                continue
            name, value = attribute['name'].lower(), html.unescape(attribute[group])
            changed = value; bindings = []
            if name in ('src', 'href', 'poster', 'background'):
                changed, binding = _replace_url(value, self.path, self.replacements)
                if binding:
                    bindings.append(binding)
            elif name == 'style':
                changed, bindings = rewrite_css(value, self.path, self.replacements)
            elif name == 'srcset':
                parts = []
                for part in value.split(','):
                    match = re.match(r'(\s*)(\S+)(.*)', part, re.S)
                    if not match:
                        parts.append(part); continue
                    target, binding = _replace_url(match[2], self.path, self.replacements)
                    parts.append(match[1] + target + match[3])
                    if binding:
                        bindings.append(binding)
                changed = ','.join(parts)
            if bindings:
                changed = html.escape(changed, quote=False)
                if group == 'double':
                    changed = changed.replace('"', '&quot;')
                elif group == 'single':
                    changed = changed.replace("'", '&#x27;')
                self.edits.append((offset + attribute.start(group), offset + attribute.end(group), changed))
                self.used.extend(bindings)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag.lower() == 'style':
            self.style_depth = max(0, self.style_depth - 1)

    def handle_data(self, data):
        if self.style_depth:
            changed, used = rewrite_css(data, self.path, self.replacements)
            if used:
                self.edits.append((self.absolute_position(), self.absolute_position() + len(data), changed))
                self.used.extend(used)


def rewrite_official_images(data, scope, page_path, plan):
    """Point official HTML at verified derivatives, preserving all HTML text."""
    if not plan or scope != SCOPE or not re.fullmatch(r'raw_import/pandorasaga\.com--[0-9a-f]{8}/clean/pages/[0-9a-f]{24}\.html', page_path):
        return data, None
    text = data.decode('utf-8'); parser = _ImageReferences(text, page_path, plan['replacements'])
    parser.feed(text); parser.close()
    if not parser.edits:
        return data, None
    for start, end, changed in sorted(parser.edits, reverse=True):
        text = text[:start] + changed + text[end:]
    updated = text.encode('utf-8')
    from bs4 import BeautifulSoup
    def retained_text(raw):
        soup = BeautifulSoup(raw, 'html.parser')
        strings = [str(node) for node in soup.find_all(string=True) if node.parent.name not in ('style', 'script')]
        labels = [(node.name, name, node[name]) for node in soup.find_all(True)
                  for name in ('alt', 'title', 'aria-label', 'placeholder', 'label', 'value') if node.has_attr(name)]
        return strings, labels
    if retained_text(updated) != retained_text(data):
        raise ValueError('Image-only localization changed archived HTML text')
    assets = set(); pending = [target for _, target in parser.used]
    while pending:
        target = pending.pop()
        if target not in assets:
            assets.add(target); pending.extend(plan['dependencies'][target])
    return updated, {'kind': 'localized-official-images', 'bundleSha256': plan['bundleSha256'],
                     'rewrittenReferences': len(parser.used), 'assetPaths': sorted(assets), 'htmlTextChanged': False}


def _validate_generation_metadata(record, method):
    _keys(record, ('method', 'imageSha256', 'imageBytes', 'promptSha256', 'promptBytes', 'promptStatus'), ('pixelPreservation',))
    statuses = ('native-recipe',) if method == NATIVE_METHOD else ('exact-request', 'reconstructed-brief')
    if record['method'] != method or record['promptStatus'] not in statuses or method == NATIVE_METHOD and 'pixelPreservation' in record:
        raise ValueError('Invalid derived image generation provenance')
    for key in ('imageSha256', 'promptSha256'):
        if not isinstance(record[key], str) or not SHA.fullmatch(record[key]):
            raise ValueError('Invalid generation provenance hash')
    _number(record['imageBytes']); _number(record['promptBytes'], maximum=100_000)
    if 'pixelPreservation' in record:
        _pixel_preservation(record['pixelPreservation'])
        if 'targetRectangle' in record['pixelPreservation'] and method != 'imagegen-text-replacement-and-pixel-preservation':
            raise ValueError('Generated crop target is only valid for a localized text mask')


def _validate_asset_bytes(record, data, extension):
    match = re.fullmatch(r'(raw_import/pandorasaga\.com--[0-9a-f]{8}/clean/)assets/[0-9a-f]{24}\.' + extension, record.get('path', ''))
    if (not match or not isinstance(record.get('bundleSha256'), str) or not SHA.fullmatch(record['bundleSha256'])
            or sha(data) != record.get('sha256') or len(data) != record.get('bytes')):
        raise ValueError('Invalid official derivative bytes or namespace')
    return match[1]


def validate_localized_derivative(record, data, originals):
    """Independently recheck review PNGs against preserved assembly assets."""
    _keys(record, ('path', 'id', 'kind', 'bundleSha256', 'sha256', 'bytes', 'width', 'height', 'format',
                   'original', 'sources', 'allowedTextRectangles', 'translationsCount', 'translationsSha256',
                   'generation', 'pixelCheck'))
    prefix = _validate_asset_bytes(record, data, 'png')
    if (record['kind'] != LOCALIZED_KIND or not isinstance(record['id'], str) or not IDENTIFIER.fullmatch(record['id'])
            or record['format'] != 'PNG' or record['path'] != _derived_path(prefix, record['bundleSha256'], record['id'], LOCALIZED_KIND, '.png')):
        raise ValueError('Invalid localized image derivative')
    _number(record['translationsCount'], maximum=256)
    if not isinstance(record['translationsSha256'], str) or not SHA.fullmatch(record['translationsSha256']):
        raise ValueError('Invalid reviewed image translation hash')
    method = record['generation'].get('method')
    if method not in (IMAGEGEN_METHOD, NATIVE_METHOD):
        raise ValueError('Invalid localized image method')
    _validate_generation_metadata(record['generation'], method)
    if method == NATIVE_METHOD and (record['generation']['imageSha256'] != record['sha256'] or record['generation']['imageBytes'] != record['bytes']):
        raise ValueError('Native prepared raster provenance differs from localized bytes')
    _keys(record['original'], ('sha256', 'bytes', 'width', 'height', 'format'))
    if (record['width'], record['height']) != (record['original']['width'], record['original']['height']):
        raise ValueError('Localized image changed original dimensions')
    localized = decode_rgba(data, record)
    sources = record['sources']
    if not isinstance(sources, list) or not sources or sources != sorted(sources, key=lambda source: source.get('path', '')):
        raise ValueError('Invalid localized source inventory')
    seen = set()
    for source in sources:
        _keys(source, ('path', 'url', 'capture', 'actualUrl')); _identity({k: source[k] for k in ('url', 'capture')})
        _identity({'url': source['actualUrl'], 'capture': source['capture']})
        path = source['path']; original = originals.get(path)
        if (path in seen or not re.fullmatch(re.escape(prefix) + r'assets/[0-9a-f]{24}\.(?:gif|png|jpe?g|webp)', path)
                or not original or original.get('scope') != SCOPE or original.get('url') != source['url']
                or original.get('capture') != source['capture'] or original.get('actual') != source['actualUrl']
                or original.get('requested') != source['url']
                or original.get('rawSha256') != record['original']['sha256']
                or sha(original['data']) != record['original']['sha256'] or len(original['data']) != record['original']['bytes']):
            raise ValueError('Localized derivative is not bound to an exact archived source')
        seen.add(path)
        before = decode_rgba(original['data'], record['original'])
        check = _checked_pixels(before, localized, record['width'], record['height'], record['allowedTextRectangles'], record['generation'])
        if check != record['pixelCheck']:
            raise ValueError('Localized derivative pixel audit changed')


def validate_advertising_derivative(record, data):
    _keys(record, ('path', 'id', 'kind', 'bundleSha256', 'sha256', 'bytes', 'width', 'height', 'format', 'lineage', 'generation'))
    prefix = _validate_asset_bytes(record, data, 'png')
    if (record['kind'] != ADVERTISING_KIND or record['id'] != 'missing-carousel-ad'
            or (record['format'], record['width'], record['height']) != ('PNG', 495, 190)
            or record['path'] != prefix + 'assets/' + sha(('official-ad:' + record['bundleSha256'] + ':' + record['id']).encode())[:24] + '.png'
            or record['lineage'] != {'xml': SOURCES['xml'], 'swf': SOURCES['swf'], 'missingArtwork': 11}):
        raise ValueError('Unpinned advertising placeholder derivative')
    _validate_generation_metadata(record['generation'], 'imagegen-editorial-ad-placeholder')
    decode_rgba(data, record)


def validate_css_derivative(record, data, originals, derivatives):
    _keys(record, ('path', 'kind', 'bundleSha256', 'format', 'sha256', 'bytes', 'originalPath', 'originalSha256', 'replacements'))
    prefix = _validate_asset_bytes(record, data, 'css')
    original_path = record['originalPath']; original = originals.get(original_path)
    if (record['kind'] != CSS_KIND or record['format'] != 'CSS'
            or not re.fullmatch(re.escape(prefix) + r'assets/[0-9a-f]{24}\.css', original_path)
            or record['path'] != _derived_path(prefix, record['bundleSha256'], original_path, CSS_KIND, '.css')
            or not original or original.get('scope') != SCOPE or sha(original['data']) != record['originalSha256']):
        raise ValueError('Derived CSS lacks its unchanged original')
    replacements = record['replacements']
    if not isinstance(replacements, list) or not replacements:
        raise ValueError('Empty derived CSS replacement list')
    mapping = {}
    for replacement in replacements:
        _keys(replacement, ('originalPath', 'derivedPath'))
        source, target = replacement['originalPath'], replacement['derivedPath']
        derivative = derivatives.get(target)
        if source in mapping or not derivative or derivative.get('bundleSha256') != record['bundleSha256']:
            raise ValueError('Unknown or duplicate CSS derivative binding')
        if derivative.get('kind') == LOCALIZED_KIND:
            valid = source in {row['path'] for row in derivative['sources']}
        elif derivative.get('kind') == CSS_KIND:
            valid = source == derivative['originalPath']
        else:
            valid = False
        if not valid:
            raise ValueError('CSS replacement does not refer to an exact original')
        mapping[source] = target
    updated, used = rewrite_css(original['data'].decode('utf-8'), original_path, mapping)
    if updated.encode('utf-8') != data or set(used) != set(mapping.items()):
        raise ValueError('Derived CSS changed outside verified image URL bindings')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--root', type=Path, required=True, help='Directory containing the manifest-relative files')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
    names = set()
    def collect(value):
        if isinstance(value, dict):
            if 'file' in value:
                names.add(value['file'])
            for child in value.values():
                collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)
    collect(manifest)
    root = args.root.resolve(); files = {}
    for name in names:
        if not isinstance(name, str) or not SAFE_FILE.fullmatch(name):
            raise ValueError('Unsafe official image input path')
        path = (root / name).resolve()
        if not path.is_relative_to(root):
            raise ValueError('Official image input escapes root')
        files[name] = path
    bundle = create_image_bundle(manifest, files, args.output)
    print(json.dumps({'status': STATUS, 'sha256': bundle['sha256'], 'images': len(bundle['images']),
                      'advertising': int(bundle['advertising'] is not None), 'pixelChecks': bundle['pixelChecks']}))


if __name__ == '__main__':
    main()
