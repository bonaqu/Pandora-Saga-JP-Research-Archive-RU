import copy
import io
import json
import sys
import unittest
from collections import defaultdict
from contextlib import contextmanager, ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urljoin
from zipfile import ZipFile

from bs4 import BeautifulSoup
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import official_2020_header as header
import build_private_review as review
from audit_private_assets import audit

PREFIX = 'raw_import/pandorasaga.com--12345678/clean/'
PAGE = PREFIX + 'pages/' + 'a' * 24 + '.html'
DESTINATION = PREFIX + 'pages/' + 'b' * 24 + '.html'


def source_document(home=True):
    content = ('<div id="container_out01"><div id="container_out02"><div id="header">'
        '<object id="FlashID" width="900" height="300">'
        '<param name="movie" value="/flash/menu.swf"><param name="wmode" value="transparent">'
        '<object data="/flash/menu.swf" type="application/x-shockwave-flash" width="900" height="300">'
        '<param name="wmode" value="transparent"></object></object></div>'
        '<p id="retained">Сохранённое содержимое</p>'
        '<a href="' + 'a' * 24 + '.html#retained">Оригинальная ссылка</a></div></div>')
    if home: content = '<div id="container">' + content + '</div>'
    return ('<!doctype html><html><head><title>Fixture</title>'
        '<link rel="stylesheet" href="/css/style.css"></head><body>' + content + '</body></html>').encode()


def record(raw):
    return {'status': 'downloaded', 'format': 'html', 'actual': 'https://pandorasaga.com/index.action',
        'requested': 'https://pandorasaga.com/index.action', 'timestamp': '20200220004206', 'sha256': header.sha(raw)}


def clean_document(raw):
    soup = BeautifulSoup(raw, 'html.parser')
    soup.link.decompose()
    soup.select_one('object').replace_with(BeautifulSoup(
        '<span class="archive-inactive">[Исторический активный блок отключён]</span>', 'html.parser').span)
    return str(soup).encode()


def zip_bytes(files):
    buf = io.BytesIO()
    with ZipFile(buf, 'w') as archive:
        for name, data in files.items(): archive.writestr(name, data)
    return buf.getvalue()


def source_zip(files, swf, frame):
    manifest = {'version': 1, 'sourceSha256': swf['sha256'], 'imageSha256': frame['sha256'],
        'actionScriptExecuted': False, 'rendererDistributionSha256': header.RENDERER['distributionSha256'],
        'files': [{'file': name, 'bytes': len(data), 'sha256': header.sha(data)} for name, data in files.items()]}
    return zip_bytes({'manifest.json': header.json_bytes(manifest), **files})


@contextmanager
def fixture_bundle():
    """Synthetic source pins keep tests independent of all private archive data."""
    with TemporaryDirectory() as td, ExitStack() as stack:
        directory = Path(td)
        original = directory / 'original.png'; edited = directory / 'edited.png'
        image = Image.new('RGBA', (900, 300), (30, 50, 80, 190)); image.save(original)
        for left, top, _, _ in header.TEXT_RECTANGLES: image.putpixel((left + 3, top + 3), (190, 80, 40, 190))
        image.save(edited)
        swf = {**header.SOURCE_SWF, 'sha256': header.sha(b'FWS-synthetic-2020'), 'bytes': len(b'FWS-synthetic-2020')}
        frame = {**header.FRAME, 'sha256': header.sha(original.read_bytes()), 'bytes': original.stat().st_size}
        menu = {'sourceSwfSha256': swf['sha256'], 'actionScriptExecuted': False, 'home': {'url': '/index.action'},
            'groups': [{'labelJapanese': '見出し' + str(i)} for i in range(6)],
            'items': [{'characterId': i, 'groupIndex': group, 'url': url, 'labelRussian': label}
                for i, (group, url, label) in header.MENU.items()]}
        parts = {swf['file']: b'FWS-synthetic-2020', frame['file']: original.read_bytes(),
            'renderer-report.json': header.json_bytes({'renderer': header.RENDERER}), 'menu-ru.json': header.json_bytes(menu)}
        source_data = source_zip(parts, swf, frame); source = directory / 'source.zip'; source.write_bytes(source_data)
        stack.enter_context(patch.object(header, 'SOURCE_PACKAGE', {'sha256': header.sha(source_data), 'bytes': len(source_data)}))
        stack.enter_context(patch.object(header, 'SOURCE_SWF', swf)); stack.enter_context(patch.object(header, 'FRAME', frame))
        prompt = directory / 'prompt.txt'; prompt.write_text('Replace the fixture lettering with Russian.', encoding='utf-8')
        def spec(file, name, picture=False):
            return {'file': name, 'sha256': header.sha(file.read_bytes()), 'bytes': file.stat().st_size,
                **({'format': 'PNG', 'width': 900, 'height': 300} if picture else {})}
        manifest = {'version': 1, 'status': header.STATUS, 'sourceHeaderBundle': spec(source, 'sources/header.zip'),
            'header': {'variant': '2020', 'kind': header.KIND, 'reviewed': True,
                'original': spec(original, 'originals/header.png', True), 'localized': spec(edited, 'localized/header.png', True),
                'allowedTextRectangles': copy.deepcopy(header.TEXT_RECTANGLES),
                'translations': [{'source': source, 'ru': ru, 'rectangle': i} for i, (source, ru) in enumerate(zip(
                    [g['labelJapanese'] for g in menu['groups']] + list(header.LOGO_LETTERING), header.LETTERING))],
                'generation': {'image': spec(edited, 'generated/header.png', True), 'prompt': spec(prompt, 'prompts/header.txt'),
                    'method': 'imagegen-text-replacement-and-pixel-preservation', 'pixelPreservation': {
                        'tool': 'sharp', 'version': '0.35.5', 'resizeKernel': 'lanczos3', 'crop': None,
                        'copyChannels': 'rgb', 'alpha': 'original', 'sourceDecoder': 'pillow-rgba',
                        'textRegions': [{'sourceRectangle': r, 'targetRectangle': r} for r in header.TEXT_RECTANGLES]}}}}
        files = {'sources/header.zip': source, 'originals/header.png': original, 'localized/header.png': edited,
            'generated/header.png': edited, 'prompts/header.txt': prompt}
        path = directory / 'bundle.zip'; bundle = header.create_bundle(manifest, files, path)
        yield directory, path, bundle, manifest, files, parts, swf, frame


class Official2020HeaderTests(unittest.TestCase):
    def test_exact_template_gate_accepts_home_and_inner_wrappers(self):
        for home in (True, False):
            raw = source_document(home)
            self.assertTrue(header.matches_template(raw, record(raw), header.SCOPE))

    def test_template_gate_rejects_foreign_changed_legacy_and_landing_headers(self):
        raw = source_document()
        for key, value in (('actual', 'https://other.invalid/index.action'), ('timestamp', '20131127091624'),
            ('timestamp', None), ('timestamp', '20211230112233'), ('sha256', '0' * 64), ('format', 'image'), ('status', 'failed')):
            bad = {**record(raw), key: value}
            self.assertFalse(header.matches_template(raw, bad, header.SCOPE), (key, value))
        self.assertFalse(header.matches_template(raw, record(raw), 'other.invalid/'))
        for changed in (raw.replace(b'width="900"', b'width="1060"'), raw.replace(b'/flash/menu.swf', b'/header.swf'),
            raw.replace(b'/css/style.css', b'/lp_2013_08/style.css'), raw.replace(b'value="transparent"', b'value="opaque"'),
            raw.replace(b'<div id="container_out01">', b'<div>'),
            raw.replace(b'<body>', b'<body><div id="header"></div>'),
            raw.replace(b'<object data=', b'<embed src="/flash/menu.swf"><object data='),
            raw.replace(b'<param name="movie"', b'<param name="movie" value="/unapproved.swf"><param name="movie"')):
            self.assertFalse(header.matches_template(changed, record(changed), header.SCOPE))

    def test_source_pins_renderer_and_all_menu_routes_are_authenticated(self):
        with fixture_bundle() as (_, _, bundle, _, _, parts, swf, frame):
            self.assertEqual(len(bundle['source']['menu']['items']), 32)
            with self.assertRaisesRegex(ValueError, 'Unpinned'):
                header.load_source_bytes(b'unreviewed')
            for kind in ('renderer', 'menu'):
                changed = dict(parts)
                if kind == 'renderer':
                    proof = json.loads(changed['renderer-report.json']); proof['renderer']['actionScriptExecuted'] = True
                    changed['renderer-report.json'] = header.json_bytes(proof)
                else:
                    proof = json.loads(changed['menu-ru.json']); proof['items'][0]['url'] = '/unreviewed.action'
                    changed['menu-ru.json'] = header.json_bytes(proof)
                data = source_zip(changed, swf, frame)
                with patch.object(header, 'SOURCE_PACKAGE', {'sha256': header.sha(data), 'bytes': len(data)}):
                    with self.assertRaisesRegex(ValueError, 'proof differs|menu differs'):
                        header.load_source_bytes(data)

    def test_bundle_requires_exact_masks_translations_and_unchanged_original_alpha(self):
        with fixture_bundle() as (directory, _, bundle, manifest, files, *_):
            self.assertEqual(bundle['pixelCheck']['outsideChangedPixels'], 0)
            item = manifest['header']
            for kind in ('mask', 'translation', 'logo-source', 'alpha', 'outside'):
                changed = copy.deepcopy(manifest); changed_files = dict(files)
                if kind == 'mask': changed['header']['allowedTextRectangles'][0][0] -= 1
                elif kind == 'translation': changed['header']['translations'][0]['ru'] = 'Непроверенный текст'
                elif kind == 'logo-source': changed['header']['translations'][-1]['source'] = 'not the original'
                else:
                    file = directory / (kind + '.png'); image = Image.open(files['localized/header.png']).convert('RGBA')
                    if kind == 'outside': image.putpixel((0, 0), (0, 0, 0, 190))
                    else:
                        left, top, _, _ = header.TEXT_RECTANGLES[0]; image.putpixel((left + 3, top + 3), (190, 80, 40, 0))
                    image.save(file); changed_files['localized/header.png'] = file
                    changed['header']['localized'] = {**item['localized'], 'sha256': header.sha(file.read_bytes()), 'bytes': file.stat().st_size}
                with self.assertRaises(ValueError, msg=kind):
                    header.create_bundle(changed, changed_files, directory / (kind + '.zip'))

    def test_native_header_preserves_exact_source_masks_and_all_alpha(self):
        from localized_official_images import NATIVE_METHOD
        with fixture_bundle() as (directory, _, _, manifest, files, *_):
            item = manifest['header']
            recipe = {'version': 1, 'method': NATIVE_METHOD,
                      'originalSha256': item['original']['sha256'],
                      'localizedSha256': item['localized']['sha256'],
                      'rectangles': item['allowedTextRectangles'],
                      'translations': item['translations'],
                      'renderer': {'tool': 'synthetic native subtitle'}}
            prompt = files['prompts/header.txt']
            def bind():
                prompt.write_bytes(header.json_bytes(recipe))
                item['generation'] = {'method': NATIVE_METHOD, 'promptStatus': 'native-recipe',
                    'image': {**item['localized'], 'file': 'generated/header.png'},
                    'prompt': {'file': 'prompts/header.txt', 'sha256': header.sha(prompt.read_bytes()),
                               'bytes': prompt.stat().st_size}}
            bind()
            good = header.create_bundle(manifest, files, directory / 'native.zip')
            self.assertEqual(good['pixelCheck']['outsideChangedPixels'], 0)
            recipe['originalSha256'] = '0' * 64
            bind()
            with self.assertRaisesRegex(ValueError, 'recipe does not bind'):
                header.create_bundle(manifest, files, directory / 'wrong-recipe.zip')
            recipe['originalSha256'] = item['original']['sha256']
            image = Image.open(files['localized/header.png']).convert('RGBA')
            left, top, _, _ = header.TEXT_RECTANGLES[-1]
            image.putpixel((left + 3, top + 3), (190, 80, 40, 0))
            image.save(files['localized/header.png'])
            data = files['localized/header.png'].read_bytes()
            item['localized'].update(sha256=header.sha(data), bytes=len(data))
            recipe['localizedSha256'] = item['localized']['sha256']
            bind()
            with self.assertRaisesRegex(ValueError, 'preserve all original alpha'):
                header.create_bundle(manifest, files, directory / 'wrong-alpha.zip')

    def test_subtitle_preparer_rejects_unpinned_prior_bundle(self):
        import repair_official_2020_subtitle as subtitle
        with TemporaryDirectory() as td:
            p = Path(td) / 'not-the-reviewed.zip'
            p.write_bytes(b'wrong input')
            with self.assertRaisesRegex(ValueError, 'pinned input'):
                subtitle.prepare(p)

    def test_insertion_exposes_only_retained_public_destinations_and_never_account_actions(self):
        with fixture_bundle() as (_, _, bundle, *_):
            raw = source_document(); clean = clean_document(raw)
            urls = [urljoin(record(raw)['actual'], v[1]) for v in header.MENU.values()]
            urls.append(record(raw)['actual'])
            pages = dict.fromkeys(urls, DESTINATION); captures = dict.fromkeys(urls, '20200102030405'); actuals = dict(zip(urls, urls))
            output, metadata, asset = header.insert_header(clean, raw, record(raw), header.SCOPE, PAGE, pages, bundle, captures, actuals)
            soup = BeautifulSoup(output, 'html.parser')
            self.assertEqual(metadata['menuEntries'], 33); self.assertEqual(metadata['localLinks'], 25)
            self.assertEqual(metadata['unavailableLinks'], 8); self.assertEqual(metadata['accountActionsDisabled'], 7)
            self.assertEqual(metadata['externalActionsDisabled'], 1)
            self.assertEqual(len(soup.select('.archive-2020-nav > details > summary > .archive-2020-hit-label')), 6)
            for ident in header.ACCOUNT_ACTIONS | header.EXTERNAL_ACTIONS:
                self.assertEqual(soup.select_one('#archive-2020-menu-' + str(ident)).name, 'span')
            self.assertFalse(soup.select('object,embed,script,iframe'))
            self.assertTrue(all('://' not in a['href'] for a in soup.find_all('a', href=True)))
            self.assertEqual(asset['width'], 900); self.assertEqual(asset['height'], 300)
            self.assertEqual(soup.select_one('#retained').get_text(), 'Сохранённое содержимое')
            again = header.insert_header(output, raw, record(raw), header.SCOPE, PAGE, pages, bundle, captures, actuals)
            self.assertEqual(again, (output, None, None))

    def test_opposite_scheme_requires_exact_actual_route_and_never_bypasses_blocked_exact_key(self):
        url = 'https://pandorasaga.com/game_data/game_data_2_01.html'; other = url.replace('https:', 'http:')
        pages = {other: DESTINATION}; captures = {other: '20200220004206'}; actuals = {other: other}
        path, binding = header.destination(url, pages, captures, actuals)
        self.assertEqual(path, DESTINATION); self.assertEqual(binding['destinationActualUrl'], other)
        self.assertEqual(binding['capture'], captures[other])
        for a, c, p in (({other: 'http://pandorasaga.com/access_denied.html'}, captures, pages),
            ({other: 'http://foreign.invalid/game_data/game_data_2_01.html'}, captures, pages),
            (actuals, {other: None}, pages), (actuals, captures, {**pages, url: None})):
            self.assertEqual(header.destination(url, p, c, a), (None, None))

    def test_insertion_preserves_every_other_byte_including_malformed_historical_body(self):
        with fixture_bundle() as (_, _, bundle, *_):
            raw = source_document(False); clean = clean_document(raw).replace(b'<p id="retained">',
                b'<br><table><tr><td>Original table</td></tr></table></br><p id="retained">')
            output, metadata, _ = header.insert_header(clean, raw, record(raw), header.SCOPE, PAGE, {}, bundle)
            self.assertIsNotNone(metadata)
            before, after = BeautifulSoup(clean, 'html.parser'), BeautifulSoup(output, 'html.parser')
            restored = output.replace(str(after.select_one('#archive-2020-header-style')).encode(), b'', 1)
            restored = restored.replace(str(after.select_one('#header')).encode(), str(before.select_one('#header')).encode(), 1)
            self.assertEqual(restored, clean)

    def test_full_build_is_deterministic_requires_bundle_for_audit_and_keeps_source_counts(self):
        with fixture_bundle() as (directory, bundle_path, _, *_), patch.object(review, 'verified_packets', return_value=(defaultdict(list), [])):
            raw = source_document(); clean = clean_document(raw); meta = record(raw)
            meta.update(raw='raw/' + 'a' * 24 + '.bin', clean='pages/' + 'a' * 24 + '.html')
            assembly = directory / 'assembly.zip'; output = directory / 'review.zip'; repeat = directory / 'repeat.zip'
            with ZipFile(assembly, 'w') as archive:
                archive.writestr('raw_import/assembly-report.json', json.dumps({'cleanedHtml': 1, 'inputs': []}))
                archive.writestr(PREFIX.removesuffix('clean/') + 'manifest.json', json.dumps({'scope': header.SCOPE, 'records': {meta['requested']: meta}}))
                archive.writestr(PREFIX + 'clean-manifest.json', json.dumps({'files': [{'path': meta['clean'], 'url': meta['requested'], 'sha256': header.sha(clean)}]}))
                archive.writestr(PAGE, clean); archive.writestr(PREFIX + 'assets/missing.svg', b'<svg/>')
                archive.writestr(PREFIX.removesuffix('clean/') + meta['raw'], raw)
            report = review.build(assembly, directory, None, None, None, output, official_header_2020=bundle_path)
            self.assertEqual(report, review.build(assembly, directory, None, None, None, repeat, official_header_2020=bundle_path))
            self.assertEqual(output.read_bytes(), repeat.read_bytes())
            self.assertEqual(report['derivedHeader2020']['pages'], 1); self.assertEqual(len(report['derivedAssets']), 1)
            self.assertEqual(report['navigation']['derivedLocalHtmlLinks'], 1)
            self.assertEqual(report['navigation']['originalLocalHtmlLinks'], 1)
            with ZipFile(output) as archive:
                self.assertFalse(any(n.endswith(('.swf', '.txt', '.js')) for n in archive.namelist()))
            with self.assertRaisesRegex(ValueError, '2020 headers require'):
                audit(assembly, output)
            decoded = audit(assembly, output, official_header_2020=bundle_path)
            self.assertEqual((decoded['assets'], decoded['images'], decoded['derivedAssets'], decoded['derivedImages']), (0, 0, 1, 1))
            self.assertEqual(decoded['derivedFiles'][0]['width'], 900)
            self.assertEqual(decoded['officialHeader2020BundleSha256'], header.sha(bundle_path.read_bytes()))


if __name__ == '__main__':
    unittest.main()
