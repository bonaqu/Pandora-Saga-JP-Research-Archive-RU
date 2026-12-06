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
from clean_wayback_html import clean_html, clean_site
from assemble_wayback import assemble
import build_private_review as review
from dom_translation import nodes
from import_common import digest, key

SOURCE = 'http://pandorasaga.com/community/screen_shot_list.action?page=1'
IMAGE = 'http://pandorasaga.com/img/screen_shot_img/113.jpg'
HANDLER = "image('/img/screen_shot_img/113.jpg',640,480)"


def record(url, data, kind='html'):
    return {'status': 'downloaded', 'requested': url, 'actual': url, 'timestamp': '20110602163125',
            'format': kind, 'mime': 'text/html' if kind == 'html' else 'image/jpeg', 'charset': 'utf-8' if kind == 'html' else None,
            'raw': 'raw/' + key(url) + '.bin', 'clean': ('pages/' if kind == 'html' else 'assets/') + key(url) + ('.html' if kind == 'html' else '.jpg'),
            'sha256': digest(data), 'bytes': len(data)}


def fixture(handler=HANDLER, href='#', source_url=SOURCE):
    raw = ('<!doctype html><html><head><title>スクリーンショット</title></head><body><table><tr><td>'
           '<img src="/img/screen_shot_img/113.jpg" alt="画像" width="160" height="120" onclick="' + handler + '">' +
           '<a href="' + href + '" onclick="' + handler + '" title="拡大する">開く</a>'
           '</td></tr></table></body></html>').encode()
    stream = io.BytesIO(); Image.new('RGB', (640, 480), (20, 40, 80)).save(stream, format='JPEG')
    image = stream.getvalue(); source = record(source_url, raw); asset = record(IMAGE, image, 'image')
    return raw, source, asset, image


class OfficialGalleryTests(unittest.TestCase):
    def test_exact_official_handler_becomes_an_ordinary_local_image_link(self):
        raw, source, asset, _ = fixture()
        clean, _ = clean_html(raw, source, {SOURCE: source, IMAGE: asset}, set())
        soup = BeautifulSoup(clean, 'html.parser')
        self.assertEqual(soup.a['href'], '../assets/' + key(IMAGE) + '.jpg')
        self.assertEqual(soup.a['title'], '拡大する')
        self.assertEqual(soup.a.get_text(), '開く')
        self.assertFalse(soup.select('[onclick],script'))
        self.assertEqual((soup.img['width'], soup.img['height']), ('160', '120'))
        values = lambda doc: [(kind, attribute, value) for kind, tag, attribute, value in nodes(doc)]
        self.assertEqual(values(soup), values(BeautifulSoup(raw, 'html.parser')))

    def test_external_code_paths_and_unbounded_dimensions_never_become_links(self):
        handlers = ["image('https://other.invalid/113.jpg',640,480)",
                    "image('//pandorasaga.com/img/screen_shot_img/113.jpg',640,480)",
                    "image('data:image/jpeg;base64,abc',640,480)",
                    "image('/img/screen_shot_img/../113.jpg',640,480)",
                    "image('/img/screen_shot_img/%2e%2e/113.jpg',640,480)",
                    "image('/img/screen_shot_img/113.jpg?redirect=1',640,480)",
                    "image('/img/screen_shot_img/113.jpg#fragment',640,480)",
                    HANDLER + ';bad()', 'return ' + HANDLER, 'window.' + HANDLER,
                    HANDLER.replace('640,480', '0,480'), HANDLER.replace('640,480', '640,1'),
                    HANDLER.replace('640,480', '8193,480'), HANDLER.replace('640,480', '8192,8192'),
                    HANDLER.replace('640,480', '0x280,480')]
        for handler in handlers:
            raw, source, asset, _ = fixture(handler=handler)
            clean, _ = clean_html(raw, source, {SOURCE: source, IMAGE: asset}, set())
            soup = BeautifulSoup(clean, 'html.parser')
            with self.subTest(handler=handler):
                self.assertEqual(soup.a['href'], '#')
                self.assertFalse(soup.select('[onclick],[data-archive-gallery-link],script'))

    def test_nonofficial_or_changed_source_cannot_authorize_static_gallery_links(self):
        for url in ('https://other.invalid/gallery', 'https://pandorasaga.com.evil.invalid/gallery',
                    'https://user@pandorasaga.com/gallery', 'https://pandorasaga.com:443/gallery'):
            raw, source, asset, _ = fixture(source_url=url)
            clean, _ = clean_html(raw, source, {url: source, IMAGE: asset}, set())
            self.assertEqual(BeautifulSoup(clean, 'html.parser').a['href'], '#', url)
        raw, source, asset, _ = fixture(); source['sha256'] = '0' * 64
        clean, _ = clean_html(raw, source, {SOURCE: source, IMAGE: asset}, set())
        self.assertEqual(BeautifulSoup(clean, 'html.parser').a['href'], '#')

    def test_missing_failed_or_misbound_image_keeps_the_inert_anchor(self):
        for field, value in [('status', 'failed'), ('format', 'html'), ('parseError', 'undecodable'),
                             ('clean', '../outside.jpg'), ('clean', 'assets/' + 'a' * 24 + '.jpg'),
                             ('raw', '../outside.bin'), ('sha256', 'not-a-hash'), ('sha256', None),
                             ('timestamp', None), ('bytes', 0), ('actual', 'https://other.invalid/113.jpg'),
                             ('actual', 'http://pandorasaga.com/img/screen_shot_img/114.jpg')]:
            raw, source, asset, _ = fixture(); asset[field] = value
            with self.subTest(field=field, value=value):
                clean, _ = clean_html(raw, source, {SOURCE: source, IMAGE: asset}, set())
                self.assertEqual(BeautifulSoup(clean, 'html.parser').a['href'], '#')
        raw, source, _, _ = fixture()
        clean, _ = clean_html(raw, source, {SOURCE: source}, set())
        self.assertEqual(BeautifulSoup(clean, 'html.parser').a['href'], '#')

    def test_recorded_actual_alias_works_but_an_unrecorded_scheme_fallback_does_not(self):
        page = SOURCE.replace('http:', 'https:'); target = IMAGE.replace('http:', 'https:')
        raw, source, asset, _ = fixture(source_url=page)
        bindings = []
        clean, _ = clean_html(raw, source, {page: source, IMAGE: asset}, set(), gallery_bindings=bindings)
        self.assertEqual(BeautifulSoup(clean, 'html.parser').a['href'], '#')
        self.assertEqual(bindings, [])
        asset['actual'] = target
        clean, _ = clean_html(raw, source, {page: source, IMAGE: asset}, set(), gallery_bindings=bindings)
        self.assertEqual(BeautifulSoup(clean, 'html.parser').a['href'], '../assets/' + key(IMAGE) + '.jpg')
        self.assertEqual((bindings[0]['originalUrl'], bindings[0]['requestedUrl'], bindings[0]['actualUrl']), (target, IMAGE, target))
        exact = {**asset, 'status': 'failed', 'requested': target}
        clean, _ = clean_html(raw, source, {page: source, IMAGE: asset, target: exact}, set())
        self.assertEqual(BeautifulSoup(clean, 'html.parser').a['href'], '#', 'A failed exact capture blocks aliases')
        other = {**asset, 'requested': IMAGE + '?another'}
        clean, _ = clean_html(raw, source, {page: source, IMAGE: asset, other['requested']: other}, set())
        self.assertEqual(BeautifulSoup(clean, 'html.parser').a['href'], '#', 'Ambiguous recorded aliases stay inert')

    def test_existing_href_wins_and_uppercase_archived_jpg_paths_are_exact(self):
        raw, source, asset, image = fixture(href='/img/screen_shot_img/114.jpg')
        url = IMAGE.replace('113.jpg', '114.jpg'); other = record(url, image, 'image')
        clean, _ = clean_html(raw, source, {SOURCE: source, IMAGE: asset, url: other}, set())
        soup = BeautifulSoup(clean, 'html.parser')
        self.assertEqual(soup.a['href'], '../assets/' + key(url) + '.jpg')
        self.assertFalse(soup.a.has_attr('data-archive-gallery-link'))
        raw, source, _, image = fixture(handler=HANDLER.replace('113.jpg', '91.JPG'))
        url = IMAGE.replace('113.jpg', '91.JPG'); asset = record(url, image, 'image')
        clean, _ = clean_html(raw, source, {SOURCE: source, url: asset}, set())
        self.assertEqual(BeautifulSoup(clean, 'html.parser').a['href'], '../assets/' + key(url) + '.jpg')

    def test_clean_generation_keeps_source_bytes_and_records_exact_image_provenance(self):
        with TemporaryDirectory() as td:
            folder = Path(td); (folder / 'raw').mkdir()
            raw, source, asset, image = fixture()
            for record_, data in ((source, raw), (asset, image)):
                (folder / record_['raw']).write_bytes(data)
            manifest = {'version': 1, 'scope': 'pandorasaga.com/', 'records': {SOURCE: source, IMAGE: asset}}
            original_manifest = json.dumps(manifest).encode(); (folder / 'manifest.json').write_bytes(original_manifest)
            clean = clean_site(folder)
            self.assertEqual((folder / 'manifest.json').read_bytes(), original_manifest)
            self.assertEqual((folder / source['raw']).read_bytes(), raw)
            self.assertEqual((folder / asset['raw']).read_bytes(), image)
            self.assertEqual((clean / asset['clean']).read_bytes(), image)
            rows = json.loads((clean / 'clean-manifest.json').read_text())['files']
            binding = next(row for row in rows if row['url'] == SOURCE)['staticGalleryLinks'][0]
            self.assertEqual((binding['originalUrl'], binding['capture'], binding['sha256']), (IMAGE, asset['timestamp'], digest(image)))
            self.assertEqual((binding['popupWidth'], binding['popupHeight']), (640, 480))
            (folder / asset['raw']).write_bytes(image + b'changed')
            with self.assertRaisesRegex(ValueError, 'raw hash mismatch'):
                clean_site(folder)

    def test_assembly_and_private_review_carry_image_link_provenance_without_new_assets(self):
        with TemporaryDirectory() as td:
            directory = Path(td); raw, source, asset, image = fixture()
            archive, assembly, review_zip = directory / 'source.zip', directory / 'assembly.zip', directory / 'review.zip'
            with ZipFile(archive, 'w') as destination:
                prefix = 'raw_import/source/'
                destination.writestr(prefix + 'manifest.json', json.dumps({'version': 1, 'scope': 'pandorasaga.com/',
                                                                          'records': {SOURCE: source, IMAGE: asset}}))
                destination.writestr(prefix + source['raw'], raw); destination.writestr(prefix + asset['raw'], image)
            report = assemble([archive], assembly)
            self.assertEqual(len(report['staticGalleryReferences']), 1)
            self.assertEqual(report['staticGalleryReferences'][0]['originalUrl'], IMAGE)
            with patch.object(review, 'verified_packets', return_value=(defaultdict(list), [])), \
                 patch.object(review, 'verify_assembly_input'):
                reviewed = review.build(assembly, directory, None, None, None, review_zip)
            self.assertEqual(len(reviewed['pages'][0]['staticGalleryLinks']), 1)
            self.assertEqual(reviewed['navigation']['staticGalleryImageLinks'], 1)
            self.assertEqual(reviewed['navigation']['localHtmlLinks'], 0)
            with ZipFile(review_zip) as retained:
                self.assertEqual(len([name for name in retained.namelist() if name.endswith('.jpg')]), 1)


if __name__ == '__main__':
    unittest.main()
