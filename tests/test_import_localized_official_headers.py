import copy
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from bs4 import BeautifulSoup
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import static_official_header as header
import localized_official_images as images
import localized_official_headers as localized
import test_import_static_official_header as fixtures
from test_import_static_official_header import source_document, clean_document, record, menu_fixture, PAGE, PREFIX


class LocalizedOfficialHeaderTests(unittest.TestCase):
    def test_bundle_checks_original_lineage_and_all_pixels_outside_the_text_mask(self):
        with TemporaryDirectory() as td:
            directory = Path(td)
            pins, source_files = fixtures.StaticOfficialHeaderTests().fixture_bundle(directory)
            original_zip = directory / 'originals.zip'
            with patch.object(header, 'HEADERS', pins):
                original_bundle = header.create_header_bundle(source_files, original_zip)
                original = source_files[pins['2010']['image']['file']]
                edited = directory / 'edited.png'
                im = Image.open(original).convert('RGBA'); im.putpixel((10, 10), (200, 80, 90, 255)); im.save(edited)
                generated = directory / 'generated.png'; generated.write_bytes(edited.read_bytes())
                prompt = directory / 'prompt.txt'; prompt.write_text('Replace the fixture lettering with Russian.', encoding='utf-8')
                def spec(file, name, image=False):
                    result = {'file': name, 'sha256': images.sha(file.read_bytes()), 'bytes': file.stat().st_size}
                    if image: result.update(width=1060, height=340, format='PNG')
                    return result
                manifest = {'version': 1, 'status': localized.STATUS,
                    'sourceHeaderBundle': spec(original_zip, 'sources/header.zip'), 'headers': [{
                        'variant': '2010', 'kind': localized.KIND, 'reviewed': True,
                        'original': spec(original, 'originals/header.png', True),
                        'localized': spec(edited, 'localized/header.png', True),
                        'allowedTextRectangles': [[10, 10, 11, 11]],
                        'translations': [{'source': 'fixture', 'ru': 'Пример', 'rectangle': 0}],
                        'generation': {'image': spec(generated, 'generated/header.png', True),
                            'prompt': spec(prompt, 'prompts/header.txt'),
                            'method': 'imagegen-text-replacement-and-pixel-preservation'}}]}
                files = {'sources/header.zip': original_zip, 'originals/header.png': original,
                         'localized/header.png': edited, 'generated/header.png': generated, 'prompts/header.txt': prompt}
                good = directory / 'localized.zip'
                bundle = localized.create_localized_headers(manifest, files, good)
                self.assertEqual(bundle['pixelChecks']['2010']['outsideChangedPixels'], 0)
                loaded = localized.load_localized_headers(good, original_bundle)
                asset = localized.localized_header_asset(PREFIX, '2010', loaded)
                localized.validate_localized_header_asset(asset, edited.read_bytes(), loaded)
                with self.assertRaises(ValueError):
                    localized.load_localized_headers(good, {'sha256': 'f' * 64})
                with self.assertRaises(ValueError):
                    localized.validate_localized_header_asset({**asset, 'variant': '2013'}, edited.read_bytes(), loaded)
                im.putpixel((0, 0), (0, 0, 0, 0)); im.save(edited)
                changed = copy.deepcopy(manifest)
                changed['headers'][0]['localized'] = spec(edited, 'localized/header.png', True)
                with self.assertRaisesRegex(ValueError, 'outside allowed text rectangles'):
                    localized.create_localized_headers(changed, files, directory / 'outside.zip')


                # Native headers use exactly the same bound recipe and strict
                # all-alpha/outside-mask checks as the other raster derivatives.
                edited.write_bytes(generated.read_bytes())
                native = copy.deepcopy(manifest)
                item = native['headers'][0]
                recipe = {'version': 1, 'method': images.NATIVE_METHOD,
                          'originalSha256': item['original']['sha256'],
                          'localizedSha256': item['localized']['sha256'],
                          'rectangles': item['allowedTextRectangles'],
                          'translations': item['translations'],
                          'renderer': {'tool': 'synthetic fixture'}}
                prompt.write_bytes(images.json_bytes(recipe))
                item['generation'].update(method=images.NATIVE_METHOD,
                    promptStatus='native-recipe', prompt=spec(prompt, 'prompts/header.txt'))
                native_bundle = localized.create_localized_headers(native, files, directory / 'native.zip')
                self.assertEqual(native_bundle['pixelChecks']['2010']['outsideChangedPixels'], 0)
                bad_recipe = copy.deepcopy(recipe);bad_recipe['originalSha256'] = '0' * 64
                prompt.write_bytes(images.json_bytes(bad_recipe))
                item['generation']['prompt'] = spec(prompt, 'prompts/header.txt')
                with self.assertRaisesRegex(ValueError, 'recipe does not bind'):
                    localized.create_localized_headers(native, files, directory / 'bad-recipe.zip')
                prompt.write_bytes(images.json_bytes(recipe))
                im = Image.open(edited).convert('RGBA')
                im.putpixel((10, 10), (200, 80, 90, 127));im.save(edited)
                generated.write_bytes(edited.read_bytes())
                item['localized'] = spec(edited, 'localized/header.png', True)
                item['generation']['image'] = spec(generated, 'generated/header.png', True)
                recipe['localizedSha256'] = item['localized']['sha256']
                prompt.write_bytes(images.json_bytes(recipe))
                item['generation']['prompt'] = spec(prompt, 'prompts/header.txt')
                with self.assertRaisesRegex(ValueError, 'preserve all original alpha'):
                    localized.create_localized_headers(native, files, directory / 'bad-alpha.zip')

    def test_localized_lettering_uses_accessible_transparent_hit_areas_without_visual_labels(self):
        raw = source_document(); clean = clean_document(raw)
        bundle = {'sha256': 'c' * 64, 'menus': {'2010': header.parse_menu(menu_fixture())}}
        localized = {'path': PREFIX + 'assets/' + 'd' * 24 + '.png',
                     'kind': 'localized-header-image', 'variant': '2010',
                     'localizationBundleSha256': 'e' * 64}
        output, metadata, asset = header.insert_header(clean, raw, record(raw), header.SCOPE,
            PAGE, {}, bundle, localized_asset=localized)
        doc = BeautifulSoup(output, 'html.parser')
        self.assertIn('archive-header-lettering-ru', doc.select_one('.archive-official-header')['class'])
        self.assertEqual(len(doc.select('.archive-header-nav > details > summary > .archive-header-hit-label')), 6)
        self.assertEqual(doc.select_one('.archive-header-download .archive-header-hit-label').get_text(), 'Скачать клиент')
        self.assertEqual(doc.select_one('.archive-official-header > img')['src'], '../assets/' + 'd' * 24 + '.png')
        self.assertTrue(metadata['imageLocalized'])
        self.assertEqual(asset, localized)
        self.assertEqual(doc.select_one('#retained').get_text(), 'Сохранённое содержимое')
        self.assertIn('html[data-reader-readable]', header.LOCALIZED_HEADER_CSS)

    def test_reviewed_regions_bind_each_generated_crop_to_one_native_text_mask(self):
        recipe = {'tool': 'sharp', 'version': '0.34.5', 'resizeKernel': 'lanczos3',
                  'crop': None, 'copyChannels': 'rgb', 'alpha': 'original', 'sourceDecoder': 'pillow-rgba',
                  'textRegions': [{'sourceRectangle': [10, 20, 50, 60], 'targetRectangle': [1, 2, 5, 6]}]}
        image = {'width': 100, 'height': 80}
        images._pixel_preservation(recipe, image)
        before = bytes([10, 20, 30, 255] * 100)
        after = bytearray(before); after[(2 * 10 + 1) * 4] = 40
        generation = {'pixelPreservation': recipe}
        check = images._checked_pixels(before, bytes(after), 10, 10, [[1, 2, 5, 6]], generation)
        self.assertEqual(check['outsideChangedPixels'], 0)
        for mutation in ('source-outside', 'different-mask', 'duplicate-target', 'conflicting-crop'):
            bad = copy.deepcopy(recipe)
            if mutation == 'source-outside': bad['textRegions'][0]['sourceRectangle'][2] = 101
            if mutation == 'different-mask': bad['textRegions'][0]['targetRectangle'][0] = 0
            if mutation == 'duplicate-target': bad['textRegions'].append(copy.deepcopy(bad['textRegions'][0]))
            if mutation == 'conflicting-crop': bad['crop'] = [0, 0, 50, 50]
            with self.assertRaises(ValueError, msg=mutation):
                images._pixel_preservation(bad, image)
                images._checked_pixels(before, bytes(after), 10, 10, [[1, 2, 5, 6]], {'pixelPreservation': bad})


if __name__ == '__main__':
    unittest.main()
