import copy
import io
import json
import sys
import unittest
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from bs4 import BeautifulSoup
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import localized_official_images as localized
import build_private_review as review
import static_official_media as media
from audit_private_assets import audit
from import_common import canonical_zip
from test_import_static_official_media import (xml_fixture, source as media_source, clean as media_clean,
                                              record as media_record, bundle as media_bundle)

PREFIX = 'raw_import/pandorasaga.com--12345678/clean/'
FOREIGN = 'raw_import/example.com--87654321/clean/'
PAGE = PREFIX + 'pages/' + 'a' * 24 + '.html'
OTHER_PAGE = FOREIGN + 'pages/' + 'b' * 24 + '.html'
IMAGE = PREFIX + 'assets/' + 'c' * 24 + '.png'
ALIAS = PREFIX + 'assets/' + 'd' * 24 + '.png'
UNLISTED = PREFIX + 'assets/' + 'e' * 24 + '.png'
CSS = PREFIX + 'assets/' + 'f' * 24 + '.css'
IMPORTED_CSS = PREFIX + 'assets/' + '1' * 24 + '.css'


def encoded(image, format='PNG', **options):
    stream = io.BytesIO(); image.save(stream, format=format, **options)
    return stream.getvalue()


def image_spec(name, data):
    with Image.open(io.BytesIO(data)) as image:
        return {'file': name, 'sha256': localized.sha(data), 'bytes': len(data),
                'width': image.width, 'height': image.height, 'format': image.format}


def fixture(directory):
    # These are tiny synthetic test pixels, never archived/user artwork.
    original = Image.new('RGBA', (6, 4), (10, 20, 30, 255))
    original.putpixel((0, 0), (40, 50, 60, 0))
    translated = original.copy(); translated.putpixel((2, 1), (200, 180, 90, 255))
    data = {'originals/news.png': encoded(original), 'localized/news.png': encoded(translated),
            'generated/news.png': encoded(Image.new('RGBA', (12, 8), (10, 40, 80, 255))),
            'prompts/news.txt': 'Replace the reviewed Japanese label with its Russian translation.'.encode()}
    source = image_spec('originals/news.png', data['originals/news.png'])
    source.update(url='http://pandorasaga.com/img/news.png', capture='20101127091624', identities=[
        {'url': 'http://pandorasaga.com/img/news.png', 'capture': '20101127091624'},
        {'url': 'https://pandorasaga.com/img/news.png', 'capture': '20111127091624'}])
    manifest = {'version': 1, 'status': localized.STATUS, 'advertising': None, 'images': [{
        'id': 'news', 'kind': localized.LOCALIZED_KIND, 'original': source,
        'localized': image_spec('localized/news.png', data['localized/news.png']),
        'allowedTextRectangles': [[1, 1, 5, 3]], 'translations': [{'ja': 'ニュース', 'ru': 'Новости', 'rectangle': 0}],
        'reviewed': True, 'generation': {'method': 'imagegen-text-replacement-and-pixel-preservation',
            'image': image_spec('generated/news.png', data['generated/news.png']),
            'prompt': {'file': 'prompts/news.txt', 'sha256': localized.sha(data['prompts/news.txt']), 'bytes': len(data['prompts/news.txt'])}}}]}
    files = {}
    for name, value in data.items():
        file = directory / name; file.parent.mkdir(parents=True, exist_ok=True); file.write_bytes(value); files[name] = file
    return manifest, files


def archive(entries, output, canonical=True):
    if not canonical:
        with ZipFile(output, 'w') as destination:
            for name, value in entries.items():
                destination.writestr(name, value)
        return
    with TemporaryDirectory() as td:
        temporary = Path(td) / 'input.zip'; archive(entries, temporary, False); canonical_zip(temporary, output)


def advertising_fixture(directory):
    pins = copy.deepcopy(localized.SOURCES)
    data = {pins['xml']['file']: xml_fixture(), pins['swf']['file']: b'FWS-inert-carousel-fixture',
            'advertising/missing-carousel-ad.png': encoded(Image.new('RGBA', (495, 190), (80, 40, 20, 255))),
            'generated/ad.png': encoded(Image.new('RGB', (990, 380), 'yellow')),
            'prompts/ad.txt': b'Create an explicitly editorial missing-ad joke.'}
    for kind in ('xml', 'swf'):
        pins[kind].update(sha256=localized.sha(data[pins[kind]['file']]), bytes=len(data[pins[kind]['file']]))
    manifest = {'version': 1, 'status': localized.STATUS, 'images': [], 'advertising': {
        'id': 'missing-carousel-ad', 'kind': localized.ADVERTISING_KIND, 'reviewed': True,
        'image': image_spec('advertising/missing-carousel-ad.png', data['advertising/missing-carousel-ad.png']),
        'lineage': {'xml': pins['xml'], 'swf': pins['swf'], 'missingArtwork': 11},
        'generation': {'method': 'imagegen-editorial-ad-placeholder',
            'image': image_spec('generated/ad.png', data['generated/ad.png']),
            'prompt': {'file': 'prompts/ad.txt', 'sha256': localized.sha(data['prompts/ad.txt']), 'bytes': len(data['prompts/ad.txt'])}}}}
    files = {}
    for name, value in data.items():
        path = directory / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(value); files[name] = path
    return manifest, files, pins


def assembly_fixture(directory, image, cycle=False, actual_image_url='https://pandorasaga.com/img/news.png'):
    basename = lambda path: Path(path).name
    html = ('<!doctype html><html><head><title>Новости</title><link rel="stylesheet" href="../assets/' + basename(CSS) + '">' +
            '<style>.inline{background:url(../assets/' + basename(IMAGE) + ')}</style></head>' +
            '<body background="../assets/' + basename(ALIAS) + '"><p title="Новости &amp; архив">Текст остаётся. ニュース</p>' +
            '<br><table><tr><td>Keep quirks</td></tr></table></br>' +
            '<img src="../assets/' + basename(IMAGE) + '" alt="Новости" style="background: url(&quot;../assets/' + basename(ALIAS) + '&quot;)">' +
            '<img src="../assets/' + basename(UNLISTED) + '" alt="Unlisted identical source">' +
            '<img srcset="../assets/' + basename(IMAGE) + ' 1x, ../assets/' + basename(ALIAS) + ' 2x" alt="Choose pixels">' +
            '<a href="../assets/' + basename(IMAGE) + '?size=full#image">Полное изображение</a></body></html>').encode()
    foreign_html = ('<!doctype html><html><head><link rel="stylesheet" href="../../../pandorasaga.com--12345678/clean/assets/' + basename(CSS) + '"></head>' +
                    '<body><img src="../../../pandorasaga.com--12345678/clean/assets/' + basename(IMAGE) + '" alt="Shared original"><p>Foreign unchanged</p></body></html>').encode()
    css = ('@import "' + basename(IMPORTED_CSS) + '"; .alias{background:url("' + basename(ALIAS) + '")}').encode()
    imported = ('/* url("' + basename(IMAGE) + '") */ .panel{background:url("' + basename(IMAGE) + '");color:#123}' +
                '.literal::before{content:\'url("' + basename(IMAGE) + '")\'}').encode()
    if cycle:
        imported = ('@import "' + basename(CSS) + '";').encode() + imported
    scope_files = {PAGE: (html, 'html', 'http://pandorasaga.com/index.action', '20101127091624'),
                   IMAGE: (image, 'image', 'http://pandorasaga.com/img/news.png', '20101127091624'),
                   ALIAS: (image, 'image', 'https://pandorasaga.com/img/news.png', '20111127091624'),
                   UNLISTED: (image, 'image', 'https://pandorasaga.com/img/different.png', '20121127091624'),
                   CSS: (css, 'css', 'http://pandorasaga.com/css/main.css', '20101127091624'),
                   IMPORTED_CSS: (imported, 'css', 'http://pandorasaga.com/css/panel.css', '20101127091624')}
    foreign_files = {OTHER_PAGE: (foreign_html, 'html', 'http://example.com/index.html', '20101127091624')}
    output = directory / 'assembly.zip'
    with ZipFile(output, 'w') as destination:
        destination.writestr('raw_import/assembly-report.json', json.dumps({'cleanedHtml': 2, 'inputs': []}))
        for prefix, scope, files in ((PREFIX, localized.SCOPE, scope_files), (FOREIGN, 'example.com/', foreign_files)):
            records = {}; clean = []
            for path, (data, kind, url, capture) in files.items():
                relative = path.removeprefix(prefix); raw_path = 'raw/' + Path(relative).name + '.bin'
                records[url] = {'status': 'downloaded', 'format': kind, 'actual': url, 'requested': url,
                    'timestamp': capture, 'sha256': localized.sha(data), 'bytes': len(data), 'clean': relative, 'raw': raw_path}
                if path == IMAGE:
                    records[url]['actual'] = actual_image_url
                clean.append({'path': relative, 'url': url, 'sha256': localized.sha(data)})
                destination.writestr(path, data); destination.writestr(prefix.removesuffix('clean/') + raw_path, data)
            destination.writestr(prefix.removesuffix('clean/') + 'manifest.json', json.dumps({'scope': scope, 'records': records}))
            destination.writestr(prefix + 'clean-manifest.json', json.dumps({'files': clean}))
            destination.writestr(prefix + 'assets/missing.svg', b'<svg/>')
    return output, {path: value[0] for path, value in {**scope_files, **foreign_files}.items()}


class LocalizedOfficialImageTests(unittest.TestCase):
    def test_explicit_english_source_labels_preserve_legacy_japanese_schema(self):
        with TemporaryDirectory() as td:
            directory = Path(td); manifest, files = fixture(directory)
            item = manifest['images'][0]
            english = {'source': 'ENTER', 'sourceLanguage': 'en', 'ru': 'Вход', 'rectangle': 0}
            item['translations'] = [english]
            bundle = localized.create_image_bundle(manifest, files, directory / 'english.zip')
            self.assertEqual(bundle['images'][0]['translations'], [english])
            for bad in ({**english, 'sourceLanguage': 'ja'}, {**english, 'source': '入口'},
                        {**english, 'source': 'Вход'}, {**english, 'source': '123'},
                        {**english, 'ja': '入口'}, {**english, 'ru': 'ENTER'},
                        {'ja': 'ENTER', 'ru': 'Вход', 'rectangle': 0}):
                item['translations'] = [bad]
                with self.subTest(translation=bad), self.assertRaises(ValueError):
                    localized.create_image_bundle(manifest, files, directory / 'bad.zip')

    def test_native_crop_target_must_be_the_exact_single_reviewed_mask(self):
        with TemporaryDirectory() as td:
            directory = Path(td); manifest, files = fixture(directory)
            item = manifest['images'][0]
            recipe = {'tool': 'sharp', 'version': '0.34.3', 'resizeKernel': 'lanczos3',
                      'crop': [0, 0, 10, 8], 'copyChannels': 'rgb', 'alpha': 'original',
                      'sourceDecoder': 'pillow-rgba', 'targetRectangle': [1, 1, 5, 3]}
            item['generation']['pixelPreservation'] = recipe
            bundle = localized.create_image_bundle(manifest, files, directory / 'target.zip')
            self.assertEqual(bundle['images'][0]['generation']['pixelPreservation'], recipe)
            metadata = localized.generation_metadata(item['generation'])
            localized._validate_generation_metadata(metadata, item['generation']['method'])
            for target in (None, [], [1, 1, 5, 4], [1, 1, 7, 3], [1, 1, 1, 3], [True, 1, 5, 3], [-1, 1, 5, 3]):
                item['generation']['pixelPreservation'] = {**recipe, 'targetRectangle': target}
                with self.subTest(target=target), self.assertRaises(ValueError):
                    localized.create_image_bundle(manifest, files, directory / 'bad.zip')

    def test_bundle_retains_exact_inputs_and_repeats_byte_for_byte(self):
        with TemporaryDirectory() as td:
            directory = Path(td); manifest, files = fixture(directory)
            first, second = directory / 'one.zip', directory / 'two.zip'
            one = localized.create_image_bundle(manifest, files, first)
            two = localized.create_image_bundle(manifest, dict(reversed(list(files.items()))), second)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertEqual(one['sha256'], two['sha256'])
            self.assertEqual(one['pixelChecks']['news'], {'maskedPixels': 8, 'outsidePixels': 16, 'changedTextPixels': 1,
                                                         'outsideChangedPixels': 0, 'outsideAlphaChangedPixels': 0})
            self.assertEqual(one['files']['originals/news.png'], files['originals/news.png'].read_bytes())
            self.assertEqual(one['manifest']['images'][0]['translations'], manifest['images'][0]['translations'])

    def test_outside_rgb_and_alpha_must_match_even_when_hashes_are_rebound(self):
        for pixel in ((70, 50, 60, 0), (40, 50, 60, 1)):
            with self.subTest(pixel=pixel), TemporaryDirectory() as td:
                directory = Path(td); manifest, files = fixture(directory)
                with Image.open(files['localized/news.png']) as source:
                    image = source.copy()
                image.putpixel((0, 0), pixel); data = encoded(image); files['localized/news.png'].write_bytes(data)
                manifest['images'][0]['localized'] = image_spec('localized/news.png', data)
                with self.assertRaisesRegex(ValueError, 'outside allowed text'):
                    localized.create_image_bundle(manifest, files, directory / 'bad.zip')

    def test_explicit_pixel_compositor_claim_also_protects_alpha_inside_text(self):
        with TemporaryDirectory() as td:
            directory = Path(td); manifest, files = fixture(directory)
            item = manifest['images'][0]; item['generation'].update(promptStatus='reconstructed-brief', pixelPreservation={
                'tool': 'sharp', 'version': '0.34.3', 'resizeKernel': 'lanczos3', 'crop': [0, 0, 10, 8],
                'copyChannels': 'rgb', 'alpha': 'original', 'sourceDecoder': 'pillow-rgba',
                'edgeFeatherPixels': 3})
            bundle = localized.create_image_bundle(manifest, files, directory / 'good.zip')
            self.assertEqual(localized.generation_metadata(item['generation'])['promptStatus'], 'reconstructed-brief')
            self.assertEqual(len(bundle['images']), 1)
            with Image.open(files['localized/news.png']) as source:
                image = source.copy()
            image.putpixel((2, 1), (200, 180, 90, 254)); data = encoded(image); files['localized/news.png'].write_bytes(data)
            item['localized'] = image_spec('localized/news.png', data)
            with self.assertRaisesRegex(ValueError, 'all original alpha'):
                localized.create_image_bundle(manifest, files, directory / 'bad.zip')

    def test_optional_edge_feather_is_preserved_in_bundle_and_audit_metadata(self):
        for feather in (None, 0, 1, 2, 3, 4):
            with self.subTest(feather=feather), TemporaryDirectory() as td:
                directory = Path(td); manifest, files = fixture(directory)
                generation = manifest['images'][0]['generation']
                recipe = {'tool': 'sharp', 'version': '0.34.3', 'resizeKernel': 'lanczos3',
                          'crop': None, 'copyChannels': 'rgb', 'alpha': 'original',
                          'sourceDecoder': 'pillow-rgba'}
                if feather is not None:
                    recipe['edgeFeatherPixels'] = feather
                generation['pixelPreservation'] = recipe
                bundle = localized.create_image_bundle(manifest, files, directory / 'images.zip')
                self.assertEqual(bundle['manifest']['images'][0]['generation']['pixelPreservation'], recipe)
                metadata = localized.generation_metadata(generation)
                localized._validate_generation_metadata(metadata, generation['method'])
                self.assertEqual(metadata['pixelPreservation'], recipe)

    def test_explicit_rgba_text_mask_roundtrips_with_inside_alpha_audit(self):
        with TemporaryDirectory() as td:
            directory = Path(td); manifest, files = fixture(directory)
            item = manifest['images'][0]
            item['generation']['pixelPreservation'] = {
                'tool': 'sharp', 'version': '0.34.3', 'resizeKernel': 'lanczos3', 'crop': None,
                'copyChannels': 'rgba', 'alpha': 'generated-inside-text-mask',
                'sourceDecoder': 'pillow-rgba', 'edgeFeatherPixels': 0}
            with Image.open(files['localized/news.png']) as source:
                image = source.copy()
            image.putpixel((2, 1), (200, 180, 90, 0)); data = encoded(image)
            files['localized/news.png'].write_bytes(data); item['localized'] = image_spec('localized/news.png', data)
            bundle = directory / 'images.zip'
            verified = localized.create_image_bundle(manifest, files, bundle)
            self.assertEqual(verified['pixelChecks']['news'], {
                'maskedPixels': 8, 'outsidePixels': 16, 'changedTextPixels': 1,
                'outsideChangedPixels': 0, 'outsideAlphaChangedPixels': 0,
                'insideAlphaChangedPixels': 1})
            assembly, originals = assembly_fixture(directory, files['originals/news.png'].read_bytes())
            output = directory / 'review.zip'
            with patch.object(review, 'verified_packets', return_value=(defaultdict(list), [])):
                report = review.build(assembly, directory, None, None, None, output, official_images=bundle)
            self.assertEqual(audit(assembly, output, official_images=bundle)['derivedImages'], 1)
            record = next(row for row in report['derivedAssets'] if row['kind'] == localized.LOCALIZED_KIND)
            self.assertEqual(record['generation']['pixelPreservation'], item['generation']['pixelPreservation'])
            with ZipFile(output) as retained:
                self.assertEqual(retained.read(IMAGE), originals[IMAGE])
                self.assertEqual(retained.read(ALIAS), originals[ALIAS])
                self.assertEqual(retained.read(record['path']), data)
            source_records = {s['path']: {'data': originals[s['path']], 'scope': localized.SCOPE,
                'url': s['url'], 'capture': s['capture'], 'actual': s['actualUrl'],
                'requested': s['url'], 'rawSha256': item['original']['sha256']} for s in record['sources']}
            mutated = copy.deepcopy(record); mutated['pixelCheck']['insideAlphaChangedPixels'] = 2
            with self.assertRaisesRegex(ValueError, 'pixel audit changed'):
                localized.validate_localized_derivative(mutated, data, source_records)
            mutated = copy.deepcopy(record)
            mutated['generation']['pixelPreservation'].update(copyChannels='rgb', alpha='original')
            with self.assertRaisesRegex(ValueError, 'all original alpha'):
                localized.validate_localized_derivative(mutated, data, source_records)
            # Rebinding hashes does not permit even one outside-mask alpha byte.
            image.putpixel((0, 0), (40, 50, 60, 1)); outside = encoded(image)
            mutated = copy.deepcopy(record); mutated.update(sha256=localized.sha(outside), bytes=len(outside))
            with self.assertRaisesRegex(ValueError, 'outside allowed text'):
                localized.validate_localized_derivative(mutated, outside, source_records)

    def test_rgba_mode_rejects_mixed_alpha_contracts_and_any_feathering(self):
        invalid = [('rgb', 'generated-inside-text-mask', 0), ('rgba', 'original', 0),
                   ('rgba', 'generated', 0), ('RGBA', 'generated-inside-text-mask', 0),
                   ('rgba', 'generated-inside-text-mask', 1), ('rgba', 'generated-inside-text-mask', 2),
                   ('rgba', 'generated-inside-text-mask', 3), ('rgba', 'generated-inside-text-mask', 4)]
        for channels, alpha, feather in invalid:
            with self.subTest(channels=channels, alpha=alpha, feather=feather), TemporaryDirectory() as td:
                directory = Path(td); manifest, files = fixture(directory)
                generation = manifest['images'][0]['generation']
                generation['pixelPreservation'] = {
                    'tool': 'sharp', 'version': '0.34.3', 'resizeKernel': 'lanczos3', 'crop': None,
                    'copyChannels': channels, 'alpha': alpha, 'sourceDecoder': 'pillow-rgba',
                    'edgeFeatherPixels': feather}
                with self.assertRaisesRegex(ValueError, 'pixel preservation|RGBA.*feather'):
                    localized.create_image_bundle(manifest, files, directory / 'bad.zip')
                with self.assertRaisesRegex(ValueError, 'pixel preservation|RGBA.*feather'):
                    localized._validate_generation_metadata(localized.generation_metadata(generation), generation['method'])

    def test_rgba_mode_can_omit_zero_feather_but_does_not_relax_outside_rgb(self):
        with TemporaryDirectory() as td:
            directory = Path(td); manifest, files = fixture(directory)
            item = manifest['images'][0]
            item['generation']['pixelPreservation'] = {
                'tool': 'sharp', 'version': '0.34.3', 'resizeKernel': 'lanczos3', 'crop': None,
                'copyChannels': 'rgba', 'alpha': 'generated-inside-text-mask', 'sourceDecoder': 'pillow-rgba'}
            good = localized.create_image_bundle(manifest, files, directory / 'good.zip')
            self.assertEqual(good['pixelChecks']['news']['insideAlphaChangedPixels'], 0)
            with Image.open(files['localized/news.png']) as source:
                image = source.copy()
            image.putpixel((0, 0), (41, 50, 60, 0)); data = encoded(image)
            files['localized/news.png'].write_bytes(data); item['localized'] = image_spec('localized/news.png', data)
            with self.assertRaisesRegex(ValueError, 'outside allowed text'):
                localized.create_image_bundle(manifest, files, directory / 'bad.zip')

    def test_edge_feather_rejects_nonintegers_and_values_outside_zero_to_four(self):
        for feather in (None, True, False, -1, 5, 1.5, '3', [], {}):
            with self.subTest(feather=feather), TemporaryDirectory() as td:
                directory = Path(td); manifest, files = fixture(directory)
                generation = manifest['images'][0]['generation']
                generation['pixelPreservation'] = {
                    'tool': 'sharp', 'version': '0.34.3', 'resizeKernel': 'lanczos3', 'crop': None,
                    'copyChannels': 'rgb', 'alpha': 'original', 'sourceDecoder': 'pillow-rgba',
                    'edgeFeatherPixels': feather}
                with self.assertRaisesRegex(ValueError, 'edge feather'):
                    localized.create_image_bundle(manifest, files, directory / 'bad.zip')
                with self.assertRaisesRegex(ValueError, 'edge feather'):
                    localized._validate_generation_metadata(
                        localized.generation_metadata(generation), generation['method'])

    def test_animated_and_resized_sources_are_rejected(self):
        with TemporaryDirectory() as td:
            directory = Path(td); manifest, files = fixture(directory)
            animated = encoded(Image.new('RGB', (6, 4), 'red'), 'GIF', save_all=True,
                               append_images=[Image.new('RGB', (6, 4), 'blue')], duration=100, loop=0)
            path = directory / 'originals/animated.gif'; path.write_bytes(animated)
            files.pop('originals/news.png'); files['originals/animated.gif'] = path
            manifest['images'][0]['original'].update(image_spec('originals/animated.gif', animated))
            with self.assertRaisesRegex(ValueError, 'frame count'):
                localized.create_image_bundle(manifest, files, directory / 'animated.zip')
        with TemporaryDirectory() as td:
            directory = Path(td); manifest, files = fixture(directory)
            data = encoded(Image.new('RGBA', (7, 4), (10, 20, 30, 255)))
            files['localized/news.png'].write_bytes(data); manifest['images'][0]['localized'] = image_spec('localized/news.png', data)
            with self.assertRaisesRegex(ValueError, 'dimensions differ'):
                localized.create_image_bundle(manifest, files, directory / 'resized.zip')

    def test_bundle_rejects_noncanonical_extra_unsafe_and_changed_members(self):
        with TemporaryDirectory() as td:
            directory = Path(td); manifest, files = fixture(directory)
            good = directory / 'good.zip'; localized.create_image_bundle(manifest, files, good)
            with ZipFile(good) as source:
                entries = {name: source.read(name) for name in source.namelist()}
            mutated = []
            raw = dict(entries); raw['originals/news.png'] += b'changed'; mutated.append((raw, True))
            raw = dict(entries); raw['generated/extra.png'] = entries['generated/news.png']; mutated.append((raw, True))
            raw = dict(entries); raw['../outside.png'] = b'unsafe'; mutated.append((raw, True))
            raw = dict(entries); raw['manifest.json'] = json.dumps(manifest).encode(); mutated.append((raw, True))
            mutated.append((entries, False))
            for number, (raw, canonical) in enumerate(mutated):
                with self.subTest(number=number):
                    bad = directory / ('bad-' + str(number) + '.zip'); archive(raw, bad, canonical)
                    with self.assertRaises(ValueError):
                        localized.load_image_bundle(bad)

    def test_masks_and_source_identity_cannot_be_broadened_implicitly(self):
        with TemporaryDirectory() as td:
            directory = Path(td); original, files = fixture(directory)
            mutations = [lambda item: item.update(reviewed=False),
                         lambda item: item.update(allowedTextRectangles=[[0, 0, 6, 4]]),
                         lambda item: item.update(allowedTextRectangles=[[1, 1, 7, 3]]),
                         lambda item: item.update(allowedTextRectangles=[[1, 1, 5, 3], [0, 0, 1, 1]]),
                         lambda item: item['original'].update(url='https://pandorasaga.com.evil.invalid/img/news.png'),
                         lambda item: item['original'].update(identities=item['original']['identities'] * 2),
                         lambda item: item['generation'].update(promptStatus='assumed-original')]
            for number, mutate in enumerate(mutations):
                manifest = copy.deepcopy(original); mutate(manifest['images'][0])
                with self.subTest(number=number), self.assertRaises(ValueError):
                    localized.create_image_bundle(manifest, files, directory / ('bad-' + str(number) + '.zip'))

    def test_official_derivatives_preserve_shared_originals_and_every_html_text_node(self):
        with TemporaryDirectory() as td:
            directory = Path(td); manifest, files = fixture(directory)
            bundle = directory / 'images.zip'; localized.create_image_bundle(manifest, files, bundle)
            assembly, original = assembly_fixture(directory, files['originals/news.png'].read_bytes())
            output, repeat = directory / 'review.zip', directory / 'repeat.zip'
            with patch.object(review, 'verified_packets', return_value=(defaultdict(list), [])):
                report = review.build(assembly, directory, None, None, None, output, official_images=bundle)
                review.build(assembly, directory, None, None, None, repeat, official_images=bundle)
            self.assertEqual(output.read_bytes(), repeat.read_bytes())
            with self.assertRaisesRegex(ValueError, 'require their verified source bundle'):
                audit(assembly, output)
            result = audit(assembly, output, official_images=bundle)
            self.assertEqual((result['assets'], result['images'], result['css']), (5, 3, 2))
            self.assertEqual((result['derivedAssets'], result['derivedImages'], result['derivedCss']), (3, 1, 2))
            self.assertEqual(result['derivedKinds'], {localized.LOCALIZED_KIND: 1, localized.CSS_KIND: 2})
            self.assertEqual(report['derivedImageLocalization']['pages'], 1)
            self.assertFalse(report['derivedImageLocalization']['htmlTextChanged'])
            image = next(row for row in report['derivedAssets'] if row['kind'] == localized.LOCALIZED_KIND)
            self.assertEqual({row['path'] for row in image['sources']}, {IMAGE, ALIAS})
            redirected = next(row for row in image['sources'] if row['path'] == IMAGE)
            self.assertEqual((redirected['url'], redirected['actualUrl']),
                             ('http://pandorasaga.com/img/news.png', 'https://pandorasaga.com/img/news.png'))
            self.assertNotIn('ニュース', json.dumps(report['derivedAssets'], ensure_ascii=False))
            self.assertNotIn('Новости', json.dumps(report['derivedAssets'], ensure_ascii=False))
            with ZipFile(output) as retained:
                for path, data in original.items():
                    if path != PAGE:
                        self.assertEqual(retained.read(path), data, path)
                transformed = retained.read(PAGE)
                before, after = BeautifulSoup(original[PAGE], 'html.parser'), BeautifulSoup(transformed, 'html.parser')
                self.assertEqual(before.body.get_text(), after.body.get_text())
                self.assertEqual(after.select_one('p')['title'], before.select_one('p')['title'])
                self.assertEqual(after.select_one('img[alt="Unlisted identical source"]')['src'], '../assets/' + Path(UNLISTED).name)
                self.assertIn(b'<br><table><tr><td>Keep quirks</td></tr></table></br>', transformed)
                css = next(row for row in report['derivedAssets'] if row.get('originalPath') == IMPORTED_CSS)
                translated_css = retained.read(css['path'])
                self.assertIn(('/* url("' + Path(IMAGE).name + '") */').encode(), translated_css)
                self.assertIn(('content:\'url("' + Path(IMAGE).name + '")\'').encode(), translated_css)
                self.assertNotIn('manifest.json', [name for name in retained.namelist() if name.startswith('originals/')])
                self.assertFalse(any(name.startswith(('generated/', 'prompts/')) for name in retained.namelist()))

    def test_audit_rechecks_pixels_and_css_even_if_output_hashes_are_updated(self):
        with TemporaryDirectory() as td:
            directory = Path(td); manifest, files = fixture(directory)
            bundle = directory / 'images.zip'; localized.create_image_bundle(manifest, files, bundle)
            assembly, _ = assembly_fixture(directory, files['originals/news.png'].read_bytes())
            output = directory / 'review.zip'
            with patch.object(review, 'verified_packets', return_value=(defaultdict(list), [])):
                review.build(assembly, directory, None, None, None, output, official_images=bundle)
            with ZipFile(output) as source:
                original_entries = {name: source.read(name) for name in source.namelist()}
            for number, kind in enumerate((localized.LOCALIZED_KIND, localized.CSS_KIND)):
                entries = dict(original_entries); report = json.loads(entries['review-manifest.json'])
                row = next(row for row in report['derivedAssets'] if row['kind'] == kind and
                           (kind == localized.LOCALIZED_KIND or row['originalPath'] == IMPORTED_CSS))
                if kind == localized.LOCALIZED_KIND:
                    with Image.open(io.BytesIO(entries[row['path']])) as source:
                        image = source.copy()
                    image.putpixel((5, 0), (255, 0, 0, 255)); data = encoded(image)
                else:
                    data = entries[row['path']].replace(b'color:#123', b'color:#456')
                entries[row['path']] = data; row.update(sha256=localized.sha(data), bytes=len(data))
                entries['review-manifest.json'] = json.dumps(report, ensure_ascii=False).encode()
                tampered = directory / ('tampered-' + str(number) + '.zip'); archive(entries, tampered)
                with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, 'differs from its verified image bundle'):
                    audit(assembly, tampered, official_images=bundle)

    def test_css_import_cycles_are_derived_without_touching_quoted_content(self):
        mapping = {CSS: PREFIX + 'assets/' + '2' * 24 + '.css', IMAGE: PREFIX + 'assets/' + '3' * 24 + '.png'}
        raw = '@import "' + Path(CSS).name + '"; a{background:URL(' + Path(IMAGE).name + ')}'
        after, used = localized.rewrite_css(raw, IMPORTED_CSS, mapping)
        self.assertEqual(set(used), set(mapping.items()))
        self.assertIn(Path(mapping[CSS]).name, after); self.assertIn(Path(mapping[IMAGE]).name, after)
        quoted = 'a::before{content:"url(' + Path(IMAGE).name + ')"} /*url(' + Path(IMAGE).name + ')*/'
        self.assertEqual(localized.rewrite_css(quoted, IMPORTED_CSS, mapping), (quoted, []))
        with TemporaryDirectory() as td:
            directory = Path(td); manifest, files = fixture(directory)
            bundle = localized.create_image_bundle(manifest, files, directory / 'images.zip')
            assembly, original = assembly_fixture(directory, files['originals/news.png'].read_bytes(), cycle=True)
            with ZipFile(assembly) as source:
                plan = localized.prepare_image_derivatives(source, bundle)
            _, info = localized.rewrite_official_images(original[PAGE], localized.SCOPE, PAGE, plan)
            self.assertEqual(len(info['assetPaths']), 3)
            self.assertIn(plan['replacements'][CSS], plan['dependencies'][plan['replacements'][IMPORTED_CSS]])

    def test_foreign_actual_source_does_not_inherit_an_official_requested_identity(self):
        with TemporaryDirectory() as td:
            directory = Path(td); manifest, files = fixture(directory)
            bundle = localized.create_image_bundle(manifest, files, directory / 'images.zip')
            assembly, _ = assembly_fixture(directory, files['originals/news.png'].read_bytes(),
                                           actual_image_url='https://other.invalid/img/news.png')
            with ZipFile(assembly) as source:
                plan = localized.prepare_image_derivatives(source, bundle)
            self.assertNotIn(IMAGE, plan['replacements'])
            self.assertIn(ALIAS, plan['replacements'])

    def test_advertising_is_a_separate_pinned_kind_without_original_pixel_claims(self):
        with TemporaryDirectory() as td:
            directory = Path(td); manifest, files, pins = advertising_fixture(directory)
            with patch.object(localized, 'SOURCES', pins):
                bundle = localized.create_image_bundle(manifest, files, directory / 'ad.zip')
                descriptor = localized.advertising_asset(PREFIX, bundle)
                localized.validate_advertising_derivative(descriptor, files['advertising/missing-carousel-ad.png'].read_bytes())
                self.assertEqual((descriptor['kind'], descriptor['width'], descriptor['height']), (localized.ADVERTISING_KIND, 495, 190))
                self.assertNotIn('original', descriptor); self.assertNotIn('pixelCheck', descriptor)
                bad = copy.deepcopy(manifest); bad['advertising']['lineage']['missingArtwork'] = 10
                with self.assertRaisesRegex(ValueError, 'unpinned carousel lineage'):
                    localized.create_image_bundle(bad, files, directory / 'bad-ad.zip')

    def test_full_media_build_writes_only_the_used_ad_without_inflating_original_images(self):
        with TemporaryDirectory() as td:
            directory = Path(td); manifest, files, pins = advertising_fixture(directory)
            bundle, assembly, output = directory / 'ad.zip', directory / 'assembly.zip', directory / 'review.zip'
            raw = media_source(); clean = media_clean(raw); record = media_record(raw)
            record.update(raw='raw/home.bin', clean='pages/' + media.HOME['pageId'] + '.html')
            page = PREFIX + record['clean']; background_path = PREFIX + 'assets/' + '9' * 24 + '.jpg'
            background = encoded(Image.new('RGB', (2048, 960), (100, 120, 80)), 'JPEG')
            asset = {'status': 'downloaded', 'format': 'image', 'actual': media.BACKGROUND_URL, 'requested': media.BACKGROUND_URL,
                     'timestamp': '20130819133600', 'sha256': localized.sha(background), 'bytes': len(background),
                     'raw': 'raw/background.bin', 'clean': background_path.removeprefix(PREFIX)}
            with ZipFile(assembly, 'w') as destination:
                destination.writestr('raw_import/assembly-report.json', json.dumps({'cleanedHtml': 1, 'inputs': []}))
                destination.writestr(PREFIX.removesuffix('clean/') + 'manifest.json', json.dumps({'scope': media.SCOPE,
                    'records': {record['requested']: record, asset['requested']: asset}}))
                destination.writestr(PREFIX + 'clean-manifest.json', json.dumps({'files': [
                    {'path': record['clean'], 'url': record['requested'], 'sha256': localized.sha(clean)},
                    {'path': asset['clean'], 'url': asset['requested'], 'sha256': localized.sha(background)}]}))
                destination.writestr(page, clean); destination.writestr(background_path, background)
                destination.writestr(PREFIX + 'assets/missing.svg', b'<svg/>')
                destination.writestr(PREFIX.removesuffix('clean/') + record['raw'], raw)
                destination.writestr(PREFIX.removesuffix('clean/') + asset['raw'], background)
            with patch.object(localized, 'SOURCES', pins), patch.object(media, 'SOURCES', pins), \
                 patch.object(media, 'HOME', {**media.HOME, 'sha256': localized.sha(raw)}), \
                 patch.object(media, 'ARTWORK', {media.BACKGROUND_URL: {**media.ARTWORK[media.BACKGROUND_URL], 'sha256': localized.sha(background)}}), \
                 patch.object(review, 'load_media_bundle', return_value=media_bundle()), \
                 patch.object(review, 'verified_packets', return_value=(defaultdict(list), [])):
                localized.create_image_bundle(manifest, files, bundle)
                result = review.build(assembly, directory, None, None, None, output,
                                      official_media=directory / 'media.zip', official_images=bundle)
                checked = audit(assembly, output, official_images=bundle)
            self.assertEqual((checked['assets'], checked['images'], checked['derivedImages']), (1, 1, 1))
            self.assertEqual(checked['derivedKinds'], {localized.ADVERTISING_KIND: 1})
            self.assertEqual(result['derivedMedia']['retainedCarouselArtwork'], 0)
            self.assertEqual(result['derivedImageLocalization']['advertisingPlaceholders'], 1)
            with ZipFile(output) as retained:
                self.assertEqual(retained.read(background_path), background)
                ad = result['pages'][0]['derivedMedia']['carousel']['placeholderArtwork']
                self.assertEqual(retained.read(ad['path']), files['advertising/missing-carousel-ad.png'].read_bytes())
                self.assertEqual(len(BeautifulSoup(retained.read(page), 'html.parser').select('img.archive-official-carousel-placeholder')), 1)


if __name__ == '__main__':
    unittest.main()
