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
import static_official_media as media
import build_private_review as review
from audit_private_assets import audit
from test_import_static_official_header import source_document

PREFIX = 'raw_import/pandorasaga.com--12345678/clean/'
PAGE = PREFIX + 'pages/' + media.HOME['pageId'] + '.html'
ASSET = PREFIX + 'assets/' + 'c' * 24 + '.jpg'


def source():
    raw = source_document('body_shadow')
    raw = raw.replace(b'</head>', b'<script src="/js/back-img.js"></script></head>')
    carousel = (b'<div class="index_main"><div class="info_bn"><object id="headerCenter" width="495" height="190">'
                b'<param name="movie" value="/banner/banner.swf"><param name="FlashVars" value="banner_info=http://pandorasaga.com/banner_pattern/gr_front.xml&amp;datetime_url=http://blog.druaga-mmo.com/watch.cgi">'
                b'<embed src="/banner/banner.swf" width="495" height="190" flashvars="banner_info=http://pandorasaga.com/banner_pattern/gr_front.xml&amp;datetime_url=https://blog.druaga-mmo.com/watch.cgi"></object>'
                b'<a href="' + media.HOME['pageId'].encode() + b'.html">Retained adjacent banner</a></div></div>')
    return raw.replace(b'<p id="retained">', carousel + b'<p id="retained">').replace(b'b' * 24, media.HOME['pageId'].encode())


def clean(raw):
    soup = BeautifulSoup(raw, 'html.parser')
    for node in soup.select('script'):
        node.decompose()
    for node in soup.select('object'):
        node.replace_with(BeautifulSoup('<span class="archive-inactive">[Исторический активный блок отключён]</span>', 'html.parser').span)
    return str(soup).encode()


def record(raw):
    return {'status': 'downloaded', 'format': 'html', 'actual': media.HOME['url'], 'requested': media.HOME['url'],
            'timestamp': media.HOME['capture'], 'sha256': media.sha(raw)}


def xml_fixture():
    parts = ['<item width="495" height="190" time="20130505193755">']
    for i, image in enumerate(media.XML_IMAGES):
        parts.append('<bnr image="http://pandorasaga.com/img/banner_img/' + image + '.jpg" link="' + media.XML_LINKS[i] +
                     '" disp_type="clipping" stop_time="' + ('7' if i == 0 else '5') +
                     '" start_time="2013-04-25 12:00" end_time="2020-04-25 12:00" target="_blank" width="495" height="190"/>')
    return (''.join(parts) + '</item>').encode()


def bundle():
    return {'sha256': 'd' * 64, 'entries': media.parse_carousel(xml_fixture())}


def assets():
    return {media.BACKGROUND_URL: {'path': ASSET, 'url': media.BACKGROUND_URL,
                                 'sha256': media.ARTWORK[media.BACKGROUND_URL]['sha256'], 'capture': '20130819133600'}}


class StaticOfficialMediaTests(unittest.TestCase):
    def test_exact_xml_order_and_links_are_required_without_schedule_simulation(self):
        raw = xml_fixture()
        self.assertEqual(len(media.parse_carousel(raw)), 11)
        for bad in (raw.replace(b'/667.jpg', b'/different.jpg'), raw.replace(b'id=6727', b'id=1'),
                    raw.replace(b'height="190"', b'height="200"', 1), raw.replace(b'<bnr ', b'<other ', 1)):
            with self.assertRaises(ValueError):
                media.parse_carousel(bad)

    def test_background_requires_scope_template_raw_hash_and_exact_script_reference(self):
        raw = source()
        non_home = PAGE.replace(media.HOME['pageId'], 'a' * 24)
        out, meta = media.insert_media(clean(raw), raw, record(raw), media.SCOPE, non_home, {}, assets(), bundle())
        self.assertIn('background', meta)
        self.assertNotIn('carousel', meta)
        for changed in (raw.replace(b'/js/back-img.js', b'/js/other.js'),
                        raw.replace(b'</head>', b'<script src="/js/back-img.js"></script></head>'),
                        raw.replace(b'body_shadow', b'main_body_base')):
            self.assertEqual(media.insert_media(clean(changed), changed, record(changed), media.SCOPE, non_home, {}, assets(), bundle()), (clean(changed), None))
        bad = record(raw);bad['sha256'] = '0' * 64
        self.assertEqual(media.insert_media(clean(raw), raw, bad, media.SCOPE, non_home, {}, assets(), bundle()), (clean(raw), None))
        self.assertEqual(media.insert_media(clean(raw), raw, record(raw), 'other.example/', non_home, {}, assets(), bundle()), (clean(raw), None))

    def test_original_background_must_match_exact_hash_capture_and_safe_asset_path(self):
        raw = source()
        for field, value in [('sha256', '0' * 64), ('capture', '20130501000000'), ('path', '../outside.jpg')]:
            bad = assets();bad[media.BACKGROUND_URL][field] = value
            with self.assertRaises(ValueError):
                media.insert_media(clean(raw), raw, record(raw), media.SCOPE, PAGE, {}, bad, bundle())
        with self.assertRaises(ValueError):
            media.insert_media(clean(raw), raw, record(raw), media.SCOPE, PAGE, {}, {}, bundle())

    def test_missing_carousel_is_a_compact_dated_notice_with_no_fake_images_or_links(self):
        raw = source();original = clean(raw)
        with patch.object(media, 'HOME', {**media.HOME, 'sha256': media.sha(raw)}):
            out, meta = media.insert_media(original, raw, record(raw), media.SCOPE, PAGE, {}, assets(), bundle())
        soup = BeautifulSoup(out, 'html.parser')
        notice = soup.select_one('.archive-official-carousel-missing')
        self.assertEqual(notice.get_text(), media.CAPTION)
        self.assertFalse(notice.select('a,img,object,embed,script'))
        self.assertEqual(meta['carousel']['listedEntries'], 11)
        self.assertEqual(meta['carousel']['retainedArtwork'], 0)
        self.assertEqual(meta['carousel']['fragments'], {'links': 0, 'targets': 0, 'missing': 0})
        self.assertFalse(meta['carousel']['scheduleSimulated'])
        self.assertEqual(meta['addedRussianLabels'], 2)
        note = soup.select_one('.archive-official-background-note')
        self.assertIn('19.08.2013', note.get_text());self.assertIn('01.05.2013', note.get_text())
        self.assertIn('не подтверждено', note['title'])
        self.assertFalse(meta['background']['pixelIdentityAtPageDateEstablished'])
        self.assertEqual(media.insert_media(out, raw, record(raw), media.SCOPE, PAGE, {}, assets(), bundle()), (out, None))

    def test_only_exact_placeholder_and_added_styles_note_change_surrounding_bytes(self):
        raw = source();original = clean(raw).replace(b'<p id="retained">', b'<br><table><tr><td>Keep quirks</td></tr></table></br><p id="retained">')
        with patch.object(media, 'HOME', {**media.HOME, 'sha256': media.sha(raw)}):
            out, _ = media.insert_media(original, raw, record(raw), media.SCOPE, PAGE, {}, assets(), bundle())
        soup = BeautifulSoup(out, 'html.parser')
        restored = out
        for selector in ('#archive-official-media-style', '.archive-official-background-note'):
            restored = restored.replace(str(soup.select_one(selector)).encode(), b'', 1)
        before = BeautifulSoup(original, 'html.parser').select_one('.info_bn > span.archive-inactive')
        restored = restored.replace(str(soup.select_one('.archive-official-carousel-missing')).encode(), str(before).encode(), 1)
        self.assertEqual(restored, original)

    def test_editorial_meme_is_confined_to_missing_ad_slot_and_preserves_surrounding_bytes(self):
        raw = source(); original = clean(raw)
        ad = {'kind': 'editorial-ad-placeholder', 'path': PREFIX + 'assets/' + 'e' * 24 + '.png',
              'sha256': 'e' * 64, 'width': 495, 'height': 190}
        with patch.object(media, 'HOME', {**media.HOME, 'sha256': media.sha(raw)}):
            out, meta = media.insert_media(original, raw, record(raw), media.SCOPE, PAGE, {}, assets(), bundle(), advertising=ad)
            available = {**assets(), bundle()['entries'][0]['image']: {'path': ASSET}}
            kept, kept_meta = media.insert_media(original, raw, record(raw), media.SCOPE, PAGE, {}, available, bundle(), advertising=ad)
            self.assertNotIn(b'archive-official-carousel-placeholder"', kept)
            self.assertNotIn('placeholderArtwork', kept_meta['carousel'])
            with self.assertRaises(ValueError):
                media.insert_media(original, raw, record(raw), media.SCOPE, PAGE, {}, assets(), bundle(), advertising={**ad, 'path': '../outside.png'})
        soup = BeautifulSoup(out, 'html.parser')
        image = soup.select_one('img.archive-official-carousel-placeholder')
        self.assertEqual(image['width'], '495'); self.assertEqual(image['height'], '190')
        self.assertIn('Архивная заглушка', image['alt'])
        self.assertEqual(meta['carousel']['retainedArtwork'], 0)
        self.assertEqual(meta['carousel']['placeholderImages'], 1)
        self.assertEqual(meta['carousel']['placeholderArtwork'], ad)
        restored = out
        for selector in ('#archive-official-media-style', '.archive-official-background-note', 'img.archive-official-carousel-placeholder'):
            restored = restored.replace(str(soup.select_one(selector)).encode(), b'', 1)
        before = BeautifulSoup(original, 'html.parser').select_one('.info_bn > span.archive-inactive')
        restored = restored.replace(str(soup.select_one('.archive-official-carousel-missing')).encode(), str(before).encode(), 1)
        self.assertEqual(restored, original)

    def test_bundle_rejects_changed_source_provenance_and_extra_members(self):
        with TemporaryDirectory() as td:
            directory = Path(td);pins = copy.deepcopy(media.SOURCES)
            background = ('bgc = new Array();\n' + ''.join('bgc[' + str(i) + '] = "url(/img/index/background_yukie.jpg)";\n' for i in range(3)) +
                          'n = Math.floor(Math.random()*bgc.length);\ndocument.body.style.backgroundImage = bgc[n]').encode()
            data = {'xml': xml_fixture(), 'background': background, 'swf': b'FWS-synthetic-inert-source'}
            files = {}
            for kind, raw in data.items():
                pins[kind].update(bytes=len(raw), sha256=media.sha(raw))
                path = directory / kind;path.write_bytes(raw);files[pins[kind]['file']] = path
            with patch.object(media, 'SOURCES', pins):
                output = directory / 'bundle.zip';media.create_media_bundle(files, output)
                self.assertEqual(len(media.load_media_bundle(output)['entries']), 11)
                with ZipFile(output) as z:entries = {n: z.read(n) for n in z.namelist()}
                for i, name in enumerate(('sources/gr_front.xml', 'sources/banner.swf', 'sources/back-img.js', 'manifest.json', 'extra.js')):
                    bad = directory / ('bad-' + str(i) + '.zip')
                    mutated = dict(entries);mutated[name] = mutated.get(name, b'') + b'changed'
                    with ZipFile(bad, 'w') as z:
                        for member, value in mutated.items():z.writestr(member, value)
                    with self.assertRaises((ValueError, json.JSONDecodeError)):media.load_media_bundle(bad)

    def test_full_build_preserves_original_image_counts_and_reports_media_separately(self):
        with TemporaryDirectory() as td:
            directory = Path(td);raw = source();original = clean(raw);meta = record(raw)
            meta.update(raw='raw/' + media.HOME['pageId'] + '.bin', clean='pages/' + media.HOME['pageId'] + '.html')
            b = io.BytesIO();Image.new('RGB', (2048, 960), (100, 120, 80)).save(b, format='JPEG');jpeg = b.getvalue()
            asset = {'status': 'downloaded', 'format': 'image', 'actual': media.BACKGROUND_URL, 'requested': media.BACKGROUND_URL,
                     'timestamp': '20130819133600', 'sha256': media.sha(jpeg), 'raw': 'raw/image.jpg', 'clean': 'assets/' + 'c' * 24 + '.jpg'}
            assembly, output = directory / 'assembly.zip', directory / 'review.zip'
            with ZipFile(assembly, 'w') as z:
                z.writestr('raw_import/assembly-report.json', json.dumps({'cleanedHtml': 1, 'inputs': []}))
                z.writestr(PREFIX.removesuffix('clean/') + 'manifest.json', json.dumps({'scope': media.SCOPE, 'records': {meta['requested']: meta, asset['requested']: asset}}))
                z.writestr(PREFIX + 'clean-manifest.json', json.dumps({'files': [
                    {'path': meta['clean'], 'url': meta['requested'], 'sha256': media.sha(original)},
                    {'path': asset['clean'], 'url': asset['requested'], 'sha256': media.sha(jpeg)}]}))
                z.writestr(PAGE, original);z.writestr(ASSET, jpeg);z.writestr(PREFIX + 'assets/missing.svg', b'<svg/>')
                z.writestr(PREFIX.removesuffix('clean/') + meta['raw'], raw);z.writestr(PREFIX.removesuffix('clean/') + asset['raw'], jpeg)
            with patch.object(media, 'ARTWORK', {media.BACKGROUND_URL: {**media.ARTWORK[media.BACKGROUND_URL], 'sha256': media.sha(jpeg)}}), \
                 patch.object(media, 'HOME', {**media.HOME, 'sha256': media.sha(raw)}), \
                 patch.object(review, 'load_media_bundle', return_value=bundle()), \
                 patch.object(review, 'verified_packets', return_value=(defaultdict(list), [])):
                report = review.build(assembly, directory, None, None, None, output, official_media=directory / 'media.zip')
                self.assertEqual(report['derivedMedia']['backgroundPages'], 1)
                self.assertEqual(report['derivedMedia']['carouselNotices'], 1)
                self.assertEqual(report['derivedMedia']['addedRussianLabels'], 2)
                self.assertEqual(report['navigation']['derivedFragmentLinks'], 0)
                decoded = audit(assembly, output)
                self.assertEqual((decoded['assets'], decoded['images']), (1, 1))
                self.assertNotIn('derivedAssets', decoded)
                with ZipFile(output) as z:
                    self.assertFalse(any(n.endswith(('.xml', '.swf', '.js')) for n in z.namelist()))


if __name__ == '__main__':
    unittest.main()
