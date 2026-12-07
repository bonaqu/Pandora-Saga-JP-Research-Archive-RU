import copy
import io
import json
import sys
import unittest
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from bs4 import BeautifulSoup
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import retained_official_styles as styles
import build_private_review as review
from audit_private_assets import audit
from import_common import key
from localized_official_images import LOCALIZED_KIND, rewrite_css
from test_import_static_official_header import source_document, clean_document, record

PREFIX = 'raw_import/pandorasaga.com--12345678/'
BASE = 'https://pandorasaga.com/'


def archive(path, changed=False, page_change=None, image_change=False, extra_dependency=False, early_template=False):
    raw = source_document('early-body' if early_template else 'main_body_base').replace(b'</head>', b'<link rel="stylesheet" media="screen" href="/img/main.css"></head>')
    page = record(raw); page['requested'] = page['actual'] = BASE + 'index.action'
    page.update(clean='pages/' + key(page['requested']) + '.html', raw='raw/' + key(page['requested']) + '.bin', bytes=len(raw))
    if early_template: page['timestamp'] = '20080627171034'
    if page_change: page.update(page_change)
    records = {page['requested']: page}; files = {}; rows = []
    image = io.BytesIO(); Image.new('RGBA', (2, 2), (25, 30, 50, 255) if not image_change else (100, 30, 50, 255)).save(image, format='PNG')
    main = 'assets/' + key(BASE + 'img/main.css') + '.css'; sub = 'assets/' + key(BASE + 'img/sub.css') + '.css'
    picture = 'assets/' + key(BASE + 'img/bg.png') + '.png'; font = 'assets/' + key(BASE + 'img/font.woff') + '.woff'
    main_css = ('/* retain this comment */\n@import "' + Path(sub).name + '" screen;\nbody{color:' + ('blue' if changed else 'red') +
        ';background-image:url("' + Path(picture).name + '")}').encode()
    sub_css = ('@import "' + Path(main).name + '" print;\n.sub_mainbox{width:' + ('700' if changed else '677') + 'px}' +
        ('@font-face{src:url("' + Path(font).name + '")}p{background:url("missing.svg#missing")}' if extra_dependency else '')).encode()
    clean = BeautifulSoup(clean_document(raw), 'html.parser'); clean.link['href'] = '../' + main
    # Keep the retained fixture's original HTML link valid in the full review.
    clean.a['href'] = key(page['requested']) + '.html'
    clean_data = str(clean).encode(); page_path = PREFIX + 'clean/' + page['clean']
    files[page_path] = clean_data; files[PREFIX + page['raw']] = raw
    rows.append({'path': page['clean'], 'url': page['requested'], 'sha256': styles.sha(clean_data)})
    resources = [(BASE + 'img/main.css', main, main_css, 'css'), (BASE + 'img/sub.css', sub, sub_css, 'css'),
                 (BASE + 'img/bg.png', picture, image.getvalue(), 'image')]
    if extra_dependency: resources.append((BASE + 'img/font.woff', font, b'wOFF-fixture-same-retained-font', 'font'))
    for url, clean_path, data, kind in resources:
        rec = {'status': 'downloaded', 'requested': url, 'actual': url, 'timestamp': '20191004200127' if changed else '20101127093447',
            'format': kind, 'raw': 'raw/' + key(url) + '.bin', 'clean': clean_path, 'bytes': len(data), 'sha256': styles.sha(data)}
        records[url] = rec; files[PREFIX + rec['raw']] = data; files[PREFIX + 'clean/' + clean_path] = data
        rows.append({'path': clean_path, 'url': url, 'sha256': styles.sha(data)})
    files[PREFIX + 'clean/assets/missing.svg'] = b'<svg xmlns="http://www.w3.org/2000/svg"/>'
    files[PREFIX + 'manifest.json'] = json.dumps({'version': 1, 'scope': styles.SCOPE, 'records': records}).encode()
    files[PREFIX + 'clean/clean-manifest.json'] = json.dumps({'files': rows}).encode()
    files['raw_import/assembly-report.json'] = json.dumps({'cleanedHtml': 1, 'inputs': []}).encode()
    with ZipFile(path, 'w') as z:
        for name, data in files.items(): z.writestr(name, data)
    return {'page': page_path, 'data': clean_data, 'main': PREFIX + 'clean/' + main,
        'sub': PREFIX + 'clean/' + sub, 'image': PREFIX + 'clean/' + picture, 'files': files}


@contextmanager
def fixture(**options):
    with TemporaryDirectory() as td:
        directory = Path(td); baseline = directory / 'baseline.zip'; current = directory / 'current.zip'
        old = archive(baseline, extra_dependency=options.get('extra_dependency', False), early_template=options.get('early_template', False)); new = archive(current, True, **options)
        pins = {styles.file_hash(baseline): {'bytes': baseline.stat().st_size, 'variant': 'base'}}
        with patch.object(styles, 'BASELINES', pins): yield directory, baseline, current, old, new


class RetainedOfficialStylesTests(unittest.TestCase):
    def test_exact_old_page_gets_complete_css_cycle_with_media_order_and_original_rules(self):
        with fixture() as (_, baseline, current, old, new), ZipFile(current) as z:
            plan = styles.prepare(z, baseline); self.assertEqual(len(plan['pages']), 1); self.assertEqual(len(plan['assets']), 2)
            metadata = plan['pages'][new['page']]; self.assertFalse(metadata['htmlTextChanged'])
            self.assertEqual(metadata['retainedDependencyCount'], 1)
            dependencies = [r for a in plan['assets'].values() for r in a['retainedDependencies']]
            self.assertTrue(dependencies[0]['byteIdentityVerified'])
            replacements = {a['source']['cleanPath']: p for p, a in plan['assets'].items()}
            for path, asset in plan['assets'].items():
                original = old['files'][asset['source']['cleanPath']]
                replay, _ = rewrite_css(original.decode(), asset['source']['cleanPath'], replacements)
                self.assertEqual(plan['data'][path], replay.encode())
                self.assertNotIn(b'color:blue', plan['data'][path]); self.assertNotIn(b'width:700px', plan['data'][path])
                self.assertFalse(asset['stylesheetRulesChanged'])
                styles.validate_asset(asset, plan['data'][path], plan)
            output, proof = styles.rewrite_page(new['data'], styles.SCOPE, new['page'], plan)
            selected = proof['stylesheetBindings'][0]['selectedPath']
            original_href = BeautifulSoup(new['data'], 'html.parser').link['href']
            derived_href = BeautifulSoup(output, 'html.parser').link['href']
            self.assertEqual(output.replace(derived_href.encode(), original_href.encode()), new['data'])
            self.assertEqual(BeautifulSoup(output, 'html.parser').link['media'], 'screen')
            styles.validate_page(output, new['page'], proof, plan)
            self.assertIn(selected, plan['assets'])

    def test_new_capture_changed_actual_or_changed_raw_cannot_inherit_old_styles(self):
        for change in ({'timestamp': '20200220004206'}, {'actual': BASE + 'other.html'}, {'sha256': 'b' * 64},
                       {'status': 'failed'}, {'parseError': 'invalid'}):
            with fixture(page_change=change) as (_, baseline, current, _, _), ZipFile(current) as z:
                plan = styles.prepare(z, baseline); self.assertEqual(plan['pages'], {}); self.assertEqual(plan['assets'], {})

    def test_identical_current_styles_are_left_in_place(self):
        with fixture() as (directory, baseline, _, old, _):
            same = directory / 'same.zip'; archive(same)
            with ZipFile(same) as z:
                plan = styles.prepare(z, baseline); self.assertEqual(plan['pages'], {})
                self.assertEqual(styles.rewrite_page(old['data'], styles.SCOPE, old['page'], plan), (old['data'], None))

    def test_early_layout_requires_its_exact_reviewed_hash_url_and_capture(self):
        with fixture(early_template=True) as (_, baseline, current, _, new), ZipFile(current) as z:
            self.assertEqual(styles.prepare(z, baseline)['pages'], {})
            manifest = json.loads(new['files'][PREFIX + 'manifest.json'])
            page = manifest['records'][BASE + 'index.action']
            for identity, expected in (((page['requested'], page['timestamp']), 1), ((page['requested'], '20080101000000'), 0)):
                with patch.object(styles, 'REVIEWED_EARLY_CONTEXTS', {page['sha256']: identity}):
                    plan = styles.prepare(z, baseline); self.assertEqual(len(plan['pages']), expected)

    def test_altered_baseline_or_a_different_same_url_image_is_rejected(self):
        with fixture(image_change=True) as (_, baseline, current, _, _), ZipFile(current) as z:
            with self.assertRaisesRegex(ValueError, 'dependency differs'):
                styles.prepare(z, baseline)
            baseline.write_bytes(baseline.read_bytes() + b'modified')
            with self.assertRaisesRegex(ValueError, 'Unpinned'):
                styles.prepare(z, baseline)

    def test_dependency_closure_verifies_fonts_and_svg_placeholders_too(self):
        with fixture(extra_dependency=True) as (_, baseline, current, _, _), ZipFile(current) as z:
            plan = styles.prepare(z, baseline); dependencies = [r for a in plan['assets'].values() for r in a['retainedDependencies']]
            self.assertEqual(len(dependencies), 3)
            self.assertTrue(any(r.get('placeholder') for r in dependencies))
            self.assertTrue(any(r.get('priorSource', {}).get('format') == 'font' for r in dependencies))

    def test_existing_verified_russian_image_derivatives_remain_in_preserved_css(self):
        with fixture() as (_, baseline, current, old, new), ZipFile(current) as z:
            target = PREFIX + 'clean/assets/' + 'e' * 24 + '.png'
            image_plan = {'bundleSha256': 'c' * 64, 'replacements': {old['image']: target},
                'assets': {target: {'path': target, 'kind': LOCALIZED_KIND}}, 'data': {target: b'verified-fixture'}}
            plan = styles.prepare(z, baseline, image_plan)
            self.assertEqual(plan['pages'][new['page']]['localizedAssetPaths'], [target])
            self.assertTrue(any(Path(target).name.encode() in data for data in plan['data'].values()))
            self.assertTrue(all(a['imageLocalizationBundleSha256'] == 'c' * 64 for a in plan['assets'].values()))

    def test_provenance_tampering_changed_reference_and_css_edits_fail_audit(self):
        with fixture() as (_, baseline, current, _, new), ZipFile(current) as z:
            plan = styles.prepare(z, baseline); output, metadata = styles.rewrite_page(new['data'], styles.SCOPE, new['page'], plan)
            changed = copy.deepcopy(metadata); changed['sourcePage']['timestamp'] = '20200101000000'
            with self.assertRaises(ValueError): styles.validate_page(output, new['page'], changed, plan)
            with self.assertRaises(ValueError): styles.validate_page(new['data'], new['page'], metadata, plan)
            asset = next(iter(plan['assets'].values()))
            with self.assertRaises(ValueError): styles.validate_asset(asset, plan['data'][asset['path']] + b'body{display:none}', plan)

    def test_real_builder_and_asset_audit_keep_all_originals_and_require_the_baseline(self):
        with fixture() as (directory, baseline, current, _, _), patch.object(review, 'verified_packets', return_value=(defaultdict(list), [])):
            output = directory / 'review.zip'; repeat = directory / 'repeat.zip'
            report = review.build(current, directory, None, None, None, output, official_style_baseline=baseline)
            self.assertEqual(report, review.build(current, directory, None, None, None, repeat, official_style_baseline=baseline))
            self.assertEqual(output.read_bytes(), repeat.read_bytes())
            self.assertEqual(report['retainedOfficialStyles']['pages'], 1)
            self.assertEqual(report['retainedOfficialStyles']['derivedCssAssets'], 2)
            with ZipFile(current) as src, ZipFile(output) as out:
                for name in src.namelist():
                    if '/clean/assets/' in name: self.assertEqual(src.read(name), out.read(name))
            with self.assertRaisesRegex(ValueError, 'exact baseline'):
                audit(current, output)
            decoded = audit(current, output, official_style_baseline=baseline)
            self.assertEqual(decoded['derivedCss'], 2); self.assertEqual(decoded['derivedImages'], 0)
            self.assertEqual(decoded['officialStyleBaselineAssemblySha256'], styles.file_hash(baseline))
            with ZipFile(output) as out: contents = {n: out.read(n) for n in out.namelist()}
            for kind in ('missing-page-provenance', 'wrong-aggregate', 'duplicate-reference'):
                bad = dict(contents); manifest = json.loads(bad['review-manifest.json'])
                if kind == 'missing-page-provenance': del manifest['pages'][0]['retainedOfficialStyles']
                elif kind == 'wrong-aggregate': manifest['retainedOfficialStyles']['pages'] = 0
                else:
                    page = manifest['pages'][0]; doc = BeautifulSoup(bad[page['path']], 'html.parser')
                    bad[page['path']] = bad[page['path']].replace(b'</head>', str(doc.link).encode() + b'</head>')
                    page['outputSha256'] = styles.sha(bad[page['path']])
                bad['review-manifest.json'] = json.dumps(manifest).encode(); target = directory / (kind + '.zip')
                with ZipFile(target, 'w') as archive:
                    for n, data in bad.items(): archive.writestr(n, data)
                with self.assertRaises(ValueError, msg=kind): audit(current, target, official_style_baseline=baseline)

    def test_a_late_page_cannot_reuse_a_valid_legacy_css_derivative_without_context(self):
        with fixture() as (directory, baseline, current, _, new), patch.object(review, 'verified_packets', return_value=(defaultdict(list), [])):
            files = dict(new['files']); manifest = json.loads(files[PREFIX + 'manifest.json'])
            original = manifest['records'][BASE + 'index.action']; url = BASE + 'late.html'
            record = {**original, 'requested': url, 'actual': url, 'timestamp': '20200220004206',
                'raw': 'raw/' + key(url) + '.bin', 'clean': 'pages/' + key(url) + '.html'}
            manifest['records'][url] = record; late_path = PREFIX + 'clean/' + record['clean']
            files[PREFIX + record['raw']] = files[PREFIX + original['raw']]; files[late_path] = new['data']
            clean = json.loads(files[PREFIX + 'clean/clean-manifest.json'])
            clean['files'].append({'path': record['clean'], 'url': url, 'sha256': styles.sha(new['data'])})
            files[PREFIX + 'manifest.json'] = json.dumps(manifest).encode()
            files[PREFIX + 'clean/clean-manifest.json'] = json.dumps(clean).encode()
            files['raw_import/assembly-report.json'] = json.dumps({'cleanedHtml': 2, 'inputs': []}).encode()
            with ZipFile(current, 'w') as out:
                for n, data in files.items(): out.writestr(n, data)
            output = directory / 'review.zip'; report = review.build(current, directory, None, None, None, output, official_style_baseline=baseline)
            self.assertEqual(report['retainedOfficialStyles']['pages'], 1)
            with ZipFile(output) as out: contents = {n: out.read(n) for n in out.namelist()}
            manifest = json.loads(contents['review-manifest.json']); old = next(r for r in manifest['pages'] if r.get('retainedOfficialStyles'))
            late = next(r for r in manifest['pages'] if r['path'] == late_path)
            old_href = BeautifulSoup(contents[old['path']], 'html.parser').link['href']
            late_href = BeautifulSoup(contents[late_path], 'html.parser').link['href']
            contents[late_path] = contents[late_path].replace(late_href.encode(), old_href.encode())
            late['outputSha256'] = styles.sha(contents[late_path]); contents['review-manifest.json'] = json.dumps(manifest).encode()
            bad = directory / 'unbound-late.zip'
            with ZipFile(bad, 'w') as out:
                for n, data in contents.items(): out.writestr(n, data)
            with self.assertRaisesRegex(ValueError, 'outside their approved page context'):
                audit(current, bad, official_style_baseline=baseline)


if __name__ == '__main__': unittest.main()
