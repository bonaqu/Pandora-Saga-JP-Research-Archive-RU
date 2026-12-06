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
import static_official_header as header
import build_private_review as review
from audit_private_assets import audit

PREFIX = 'raw_import/pandorasaga.com--12345678/clean/'
PAGE = PREFIX + 'pages/' + 'a' * 24 + '.html'
DESTINATION = PREFIX + 'pages/' + 'b' * 24 + '.html'


def source_document(template='main_body_base', width='1060', height='340', menu='/menu.txt'):
    return ('<!doctype html><html><head><title>Fixture</title></head><body><div class="' + template + '">' +
            '<div class="header"><div id="headerflash"><object id="header" width="' + width + '" height="' + height + '">' +
            '<param name="movie" value="/header.swf"><param name="FlashVars" value="menu_file=' + menu + '">' +
            '<embed src="/header.swf" width="' + width + '" height="' + height + '" flashvars="menu_file=' + menu + '" type="application/x-shockwave-flash"></object></div></div>' +
            '<p id="retained">Сохранённое содержимое</p><a href="' + 'b' * 24 + '.html">Оригинальная ссылка</a></div></body></html>').encode()


def clean_document(raw):
    soup = BeautifulSoup(raw, 'html.parser')
    soup.select_one('object').replace_with(BeautifulSoup('<span class="archive-inactive">[Исторический активный блок отключён]</span>', 'html.parser').span)
    return str(soup).encode()


def record(raw, variant='2010'):
    return dict(status='downloaded', format='html', actual='https://pandorasaga.com/index.action',
                requested='https://pandorasaga.com/index.action', timestamp=variant + '1127091624', sha256=header.sha(raw))


def menu_fixture():
    return '\r\n'.join('■' + labels[0] + '\r\n&url' + key + '=/fixture-' + key + '.html&\r\n&target' + key + '=_top&'
                       for key, labels in header.MENU_LABELS.items()).encode('cp932')


class StaticOfficialHeaderTests(unittest.TestCase):
    def test_exact_template_gate_accepts_home_without_sub_mainbox(self):
        for variant, template in [('2010', 'main_body_base'), ('2013', 'body_shadow')]:
            raw = source_document(template)
            self.assertEqual(header.header_variant(raw, record(raw, variant), header.SCOPE), variant)

    def test_foreign_changed_or_unrecognized_headers_are_not_replaced(self):
        raw = source_document()
        for key, value in [('actual', 'https://other.example/index.action'), ('timestamp', '20131127091624'),
                           ('sha256', '0' * 64), ('format', 'image'), ('status', 'failed')]:
            meta = record(raw);meta[key] = value
            self.assertIsNone(header.header_variant(raw, meta, header.SCOPE))
        self.assertIsNone(header.header_variant(raw, record(raw), 'other.example/'))
        for bad in (source_document('unknown'), source_document(width='1086', height='300'), source_document(menu='/other.txt'),
                    raw.replace(b'/header.swf', b'/different.swf'), raw.replace(b'<embed src="/header.swf" width="1060"', b'<embed src="/header.swf" width="wrong"'),
                    raw.replace(b'<div class="main_body_base">', b'<div class="main_body_base body_shadow">')):
            self.assertIsNone(header.header_variant(bad, record(bad), header.SCOPE))

    def test_menu_parser_requires_labels_unique_keys_and_local_absolute_paths(self):
        raw = menu_fixture()
        parsed = header.parse_menu(raw)
        self.assertEqual(len(parsed), 36)
        self.assertEqual(parsed[0]['labelRussian'], 'Главная страница')
        for changed in (raw.replace(b'/fixture-01_01.html', b'https://external.invalid/a'),
                        raw.replace(b'/fixture-01_01.html', b'//external.invalid/a'),
                        raw.replace(b'&target01_01=_top&', b'&target01_01=_blank&'),
                        raw + b'\r\n&url01_01=/duplicate.html&', raw.replace(b'&url01_01=', b'&url99_99=')):
            with self.assertRaises(ValueError):
                header.parse_menu(changed)

    def test_insertion_preserves_body_and_original_links_and_never_activates_missing_targets(self):
        raw = source_document();clean = clean_document(raw)
        bundle = {'sha256': 'c' * 64, 'menus': {'2010': header.parse_menu(menu_fixture())}}
        index = {'https://pandorasaga.com/fixture-00_01.html': DESTINATION,
                 # An opposite scheme may be an explicit navigation fallback;
                 # it is never counted as a newly recovered source capture.
                 'http://pandorasaga.com/fixture-01_01.html': DESTINATION}
        captures={'http://pandorasaga.com/fixture-01_01.html':'20101128012255'}
        actuals={'http://pandorasaga.com/fixture-01_01.html':'http://pandorasaga.com/fixture-01_01.html'}
        output, metadata, asset = header.insert_header(clean, raw, record(raw), header.SCOPE, PAGE, index, bundle,captures,actuals)
        soup = BeautifulSoup(output, 'html.parser');original = BeautifulSoup(clean, 'html.parser')
        self.assertEqual(metadata['localLinks'], 2)
        self.assertEqual(metadata['unavailableLinks'], 34)
        self.assertEqual(metadata['navigationFallbackLinks'],1)
        self.assertEqual(metadata['addedRussianLabels'], 42)
        self.assertEqual(len(soup.select('.archive-header-nav > details > summary')), 6)
        self.assertEqual(soup.select_one('#archive-header-menu-00_01')['href'], 'b' * 24 + '.html')
        fallback=soup.select_one('#archive-header-menu-01_01')
        self.assertEqual(fallback.name,'a');self.assertEqual(fallback['href'],'b'*24+'.html')
        self.assertEqual(fallback['data-archive-navigation-requested'],'https://pandorasaga.com/fixture-01_01.html')
        self.assertEqual(fallback['data-archive-navigation-destination'],'http://pandorasaga.com/fixture-01_01.html')
        self.assertEqual(fallback['data-archive-navigation-capture'],'20101128012255')
        unavailable = soup.select_one('#archive-header-menu-01_02')
        self.assertEqual(unavailable.name, 'span');self.assertNotIn('href', unavailable.attrs)
        self.assertEqual(unavailable['aria-disabled'], 'true')
        self.assertFalse(soup.select('object,embed,script,form'))
        self.assertEqual(soup.select_one('.archive-official-header > img')['src'], '../assets/' + header.HEADERS['2010']['image']['sha256'][:24] + '.png')
        self.assertEqual(asset['kind'], 'static-rendered-frame')
        soup.select_one('#headerflash').replace_with(copy.deepcopy(original.select_one('#headerflash')))
        soup.select_one('#archive-official-header-style').decompose()
        self.assertEqual(str(soup), str(original))
        unchanged = header.insert_header(output, raw, record(raw), header.SCOPE, PAGE, index, bundle)
        self.assertEqual(unchanged, (output, None, None))
        changed = clean.replace(b'[', b'[Changed ', 1)
        self.assertEqual(header.insert_header(changed, raw, record(raw), header.SCOPE, PAGE, index, bundle), (changed, None, None))

    def test_scheme_fallback_rejects_denied_changed_and_unknown_actual_routes(self):
        raw=source_document();clean=clean_document(raw)
        bundle={'sha256':'c'*64,'menus':{'2010':header.parse_menu(menu_fixture())}}
        alternate='http://pandorasaga.com/fixture-01_01.html'
        for actual in ('https://pandorasaga.com/deny.action','http://pandorasaga.com/fixture-01_01.html?id=other',
                       'https://other.invalid/fixture-01_01.html',None):
            output,meta,_=header.insert_header(clean,raw,record(raw),header.SCOPE,PAGE,{alternate:DESTINATION},bundle,
                                              {alternate:'20101127182201'},{alternate:actual})
            link=BeautifulSoup(output,'html.parser').select_one('#archive-header-menu-01_01')
            self.assertEqual(link.name,'span');self.assertNotIn('href',link.attrs)
            self.assertEqual(meta['navigationFallbackLinks'],0)
            self.assertEqual(meta['localSectionLinks'],0)

    def test_exact_access_denied_document_remains_reviewable_but_is_not_section_content(self):
        raw=source_document();clean=clean_document(raw)
        bundle={'sha256':'c'*64,'menus':{'2010':header.parse_menu(menu_fixture())}}
        exact='https://pandorasaga.com/fixture-01_01.html'
        output,meta,_=header.insert_header(clean,raw,record(raw),header.SCOPE,PAGE,{exact:DESTINATION},bundle,
                                          {exact:'20101127182201'},{exact:'https://pandorasaga.com/deny.action'})
        link=BeautifulSoup(output,'html.parser').select_one('#archive-header-menu-01_01')
        self.assertEqual(link.name,'a');self.assertEqual(link['data-archive-service-required'],'authentication')
        self.assertIn('отказа в доступе',link['title'])
        self.assertEqual((meta['localLinks'],meta['localSectionLinks'],meta['authenticationRequiredLinks']),(1,0,1))
        entry=next(r for r in meta['links'] if r['key']=='01_01')
        self.assertEqual(entry['recordedRedirect']['destinationActualUrl'],'https://pandorasaga.com/deny.action')
        self.assertNotIn('navigationFallback',entry)

    def fixture_bundle(self, directory):
        pins = copy.deepcopy(header.HEADERS);files = {}
        for variant, specs in pins.items():
            b = io.BytesIO();Image.new('RGBA', (1060, 340), (50, 80, 90, 255) if variant == '2010' else (100, 80, 90, 255)).save(b, format='PNG')
            parts = {'swf': b'FWS-synthetic-' + variant.encode(), 'menu': menu_fixture(), 'image': b.getvalue()}
            for kind, raw in parts.items():
                specs[kind]['bytes'] = len(raw);specs[kind]['sha256'] = header.sha(raw)
                file = directory / (variant + '-' + kind)
                file.write_bytes(raw);files[specs[kind]['file']] = file
        return pins, files

    def test_insertion_does_not_reserialize_malformed_historical_body(self):
        raw=source_document();clean=clean_document(raw).replace(b'<p id="retained">',b'<br><table><tr><td>Original table</td></tr></table></br><p id="retained">')
        bundle={'sha256':'c'*64,'menus':{'2010':header.parse_menu(menu_fixture())}}
        output,metadata,_=header.insert_header(clean,raw,record(raw),header.SCOPE,PAGE,{},bundle)
        self.assertIsNotNone(metadata)
        original=BeautifulSoup(clean,'html.parser');derived=BeautifulSoup(output,'html.parser')
        restored=output.replace(str(derived.select_one('#archive-official-header-style')).encode(),b'',1)
        restored=restored.replace(str(derived.select_one('#headerflash')).encode(),str(original.select_one('#headerflash')).encode(),1)
        self.assertEqual(restored,clean,'all bytes outside the exact placeholder and inserted style must remain unchanged')

    def test_bundle_rejects_modified_sources_renders_provenance_and_extra_members(self):
        with TemporaryDirectory() as td:
            directory = Path(td);pins, files = self.fixture_bundle(directory)
            bundle = directory / 'header.zip'
            with patch.object(header, 'HEADERS', pins):
                header.create_header_bundle(files, bundle)
                loaded = header.load_header_bundle(bundle)
                self.assertEqual(set(loaded['images']), {'2010', '2013'})
                with ZipFile(bundle) as z:original = {name: z.read(name) for name in z.namelist()}
                mutations = []
                for name in ('sources/header-2010.swf', 'sources/menu-2010.txt', 'rendered/header-2010.png'):
                    changed = dict(original);changed[name] += b'changed';mutations.append(changed)
                manifest = json.loads(original['manifest.json']);manifest['renderer']['actionScriptExecuted'] = True
                changed = dict(original);changed['manifest.json'] = json.dumps(manifest).encode();mutations.append(changed)
                changed = dict(original);changed['unreviewed.js'] = b'alert(1)';mutations.append(changed)
                for i, entries in enumerate(mutations):
                    bad = directory / ('bad-' + str(i) + '.zip')
                    with ZipFile(bad, 'w') as z:
                        for name, value in entries.items():z.writestr(name, value)
                    with self.assertRaises(ValueError):header.load_header_bundle(bad)

    def test_full_build_keeps_derivatives_out_of_original_asset_counts(self):
        with TemporaryDirectory() as td:
            directory = Path(td);pins, files = self.fixture_bundle(directory)
            bundle = directory / 'header.zip';assembly = directory / 'assembly.zip';output = directory / 'review.zip'
            raw = source_document().replace(('b' * 24 + '.html').encode(), ('a' * 24 + '.html').encode());clean = clean_document(raw);meta = record(raw)
            meta.update(raw='raw/' + 'a' * 24 + '.bin', clean='pages/' + 'a' * 24 + '.html')
            with ZipFile(assembly, 'w') as z:
                z.writestr('raw_import/assembly-report.json', json.dumps({'cleanedHtml': 1, 'inputs': []}))
                z.writestr(PREFIX.removesuffix('clean/') + 'manifest.json', json.dumps({'scope': header.SCOPE, 'records': {meta['requested']: meta}}))
                z.writestr(PREFIX + 'clean-manifest.json', json.dumps({'files': [{'path': meta['clean'], 'url': meta['requested'], 'sha256': header.sha(clean)}]}))
                z.writestr(PAGE, clean);z.writestr(PREFIX + 'assets/missing.svg', b'<svg/>')
                z.writestr(PREFIX.removesuffix('clean/') + meta['raw'], raw)
            with patch.object(header, 'HEADERS', pins), patch.object(review, 'verified_packets', return_value=(defaultdict(list), [])):
                header.create_header_bundle(files, bundle)
                report = review.build(assembly, directory, None, None, None, output, official_header=bundle)
                self.assertEqual(report['derivedHeader']['pages'], 1)
                self.assertEqual(len(report['derivedAssets']), 1)
                self.assertEqual(report['pages'][0]['nodes'], 0)
                with ZipFile(output) as z:
                    self.assertFalse(any(name.endswith(('.swf', '.txt', '.js')) for name in z.namelist()))
                decoded = audit(assembly, output)
                self.assertEqual((decoded['assets'], decoded['images'], decoded['derivedAssets'], decoded['derivedImages']), (0, 0, 1, 1))
                self.assertEqual(decoded['derivedFiles'][0]['width'], 1060)


if __name__ == '__main__':
    unittest.main()
