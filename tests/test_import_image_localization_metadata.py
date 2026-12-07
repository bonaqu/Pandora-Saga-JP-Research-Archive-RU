"""Exercise release evidence gates without running the site generation."""
import ast
import copy
import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def checker():
    path = ROOT / 'scripts/check.py'
    tree = ast.parse(path.read_text(encoding='utf-8'))
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                 and node.name in ('check_derived_image_localization', 'check_derived_header_presentation',
                                   'check_derived_header_2020', 'check_retained_official_styles')]
    header = next(node for node in tree.body if isinstance(node, ast.If)
                  and isinstance(node.test, ast.Compare) and isinstance(node.test.left, ast.Constant)
                  and node.test.left.value == 'derivedPresentation')
    namespace = {'re': re}
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), 'exec'), namespace)
    header_code = compile(ast.Module(body=[header], type_ignores=[]), str(path), 'exec')

    def check(value):
        namespace['check_derived_image_localization'](value)
        exec(header_code, {**namespace, 'assembly': value, 'review': value['privateReview']})
    return check


def fixture():
    # Tiny synthetic counts: two approved images, one used by base and both
    # used by extended. Both modes retain the same two official header frames.
    source = 'a' * 64
    assembly_hash = {'base': 'b' * 64, 'extended': 'c' * 64}
    review_hash = {'base': 'd' * 64, 'extended': 'e' * 64}
    previous_assembly = {'base': 'f' * 64, 'extended': '1' * 64}
    kinds = {
        'base': {'static-rendered-frame': 2, 'localized-image': 1,
                 'editorial-ad-placeholder': 1, 'localized-official-css': 1},
        'extended': {'static-rendered-frame': 2, 'localized-image': 2,
                     'editorial-ad-placeholder': 1, 'localized-official-css': 2}}
    retained = {'kind': 'localized-official-image-presentation', 'sourceSha256': source,
                'manifest': 'raw-wayback-dump/direct-sources/source-' + source + '/manifest.json',
                'ciphertextSha256': '2' * 64, 'ciphertextBytes': 100, 'encryptedParts': 1}
    frames = [{'kind': 'static-flash-presentation', 'sourceSha256': '7' * 64},
              {'kind': 'static-flash-presentation', 'sourceSha256': '8' * 64}]
    result = {
        'privateArchiveSha256': assembly_hash['base'], 'formats': {'html': 3},
        'privateReview': {'nodes': 10, 'officialHtmlTotal': 2,
            'navigation': {'archiveSha256': review_hash['base']},
            'assetDecodeAudit': {'assemblySha256': assembly_hash['base'], 'reviewSha256': review_hash['base'],
                'officialImagesBundleSha256': source, 'derivedAssets': 5,
                'derivedImages': 4, 'derivedCss': 1, 'derivedKinds': kinds['base']}},
        'localStaticPilot': {'assemblySha256': assembly_hash['extended'], 'reviewSha256': review_hash['extended'],
                            'derivedImages': 5, 'derivedCss': 2, 'derivedKinds': kinds['extended']},
        'directSourceRetention': {'localizedImagePresentationPackages': 1, 'packages': frames + [retained]},
        'sourcePreservation': {mode: {'previousAssemblySha256': previous_assembly[mode], 'previousSelectedCaptures': 4}
                               for mode in ('base', 'extended')},
        'derivedPresentation': {'version': 1, 'status': 'static-derived-presentation-only',
            'derivedImages': 2, 'packages': frames, 'note': 'Two source-derived frames.',
            **{mode: {'kind': 'static-rendered-frame', 'bundleSha256': '7' * 64,
                      'pages': 2, 'addedRussianLabels': 84, 'unavailableLinks': 2}
               for mode in ('base', 'extended')}}}
    original = {mode: {'version': 1, 'previousAssemblySha256': previous_assembly[mode],
                      'assemblySha256': assembly_hash[mode], 'previousReviewSha256': '3' * 64,
                      'reviewSha256': review_hash[mode], 'previousRawCaptures': 4,
                      'allPriorRawCaptureBytesAndIdentitiesPreserved': True,
                      'originalImageFilesPreserved': 1, 'originalFontFilesPreserved': 1,
                      'originalCssFilesPreserved': 1, 'originalAssetPathsPreserved': 3,
                      'originalNonCssAssetBytesUnchanged': True, 'cssFilesWithReferenceOnlyChanges': 0,
                      'byteIdenticalAssetBytes': 100, 'note': 'Original resources preserved.'}
                for mode in ('base', 'extended')}
    control = {'version': 2, 'status': 'verified-original-and-header-text-preserved',
               'controlReviewSha256': '4' * 64, 'finalReviewSha256': review_hash['extended'],
               'officialImagesBundleSha256': source, 'html': 3, 'originalEditorialNodes': 10,
               'derivedHeaderLabelsCompared': 84, 'headerPagesWithExactReinsertion': 2,
               'mediaPagesReversedWithExactReinsertion': 1, 'localizedImagePageRewritesReproduced': 2,
               'allOrderedTextAndTextAttributesPreserved': True, 'allOtherHtmlBytesPreserved': True,
               'scope': 'Exact synthetic control fixture.'}
    result['originalAssetPreservation'] = original
    result['derivedMediaPresentation'] = {'controlTextPreservation': control,
                                         'byteSurgeryProof': {'extended': {'verifiedMediaPages': 1}}}
    result['derivedImageLocalization'] = {
        'version': 1, 'status': 'verified-separate-russian-image-presentation',
        'sourceBundleSha256': source, 'retainedPackage': retained, 'presentationModuleSha256': '5' * 64,
        'reviewedImages': 2,
        'pixelChecks': {name: {'maskedPixels': 10, 'outsidePixels': 20, 'changedTextPixels': 8,
                               'outsideChangedPixels': 0, 'outsideAlphaChangedPixels': 0}
                        for name in ('first', 'second')},
        'derivedKinds': kinds, 'htmlTextChanged': False, 'originalAssetsPreserved': original,
        'assetAuditBindings': {mode: {'assemblySha256': assembly_hash[mode], 'reviewSha256': review_hash[mode],
                                      'officialImagesBundleSha256': source}
                               for mode in ('base', 'extended')},
        'controlTextPreservation': control, 'note': 'Distinct localized derivatives.',
        **{mode: {'kind': 'localized-official-images', 'bundleSha256': source, 'reviewedImages': 2,
                   'pages': 1 if mode == 'base' else 2, 'rewrittenReferences': 3,
                   'localizedImages': kinds[mode]['localized-image'], 'derivedCss': kinds[mode]['localized-official-css'],
                   'advertisingPlaceholders': 1, 'htmlTextChanged': False}
            for mode in ('base', 'extended')}}
    return result


def set_value(value, path, replacement):
    node = value
    for part in path[:-1]:
        node = node[part]
    node[path[-1]] = replacement


class ImageLocalizationMetadataTests(unittest.TestCase):
    def setUp(self):
        self.check = checker()

    def test_published_legacy_metadata_and_minimal_old_shape_remain_valid(self):
        old = json.loads((ROOT / 'data/assembly-progress.json').read_text(encoding='utf-8'))
        self.check(old)
        self.check({'privateReview': {}})
        legacy = fixture()
        for field in ('derivedImageLocalization', 'derivedMediaPresentation', 'originalAssetPreservation'):
            legacy.pop(field)
        asset = legacy['privateReview']['assetDecodeAudit']
        asset.update(derivedImages=2, derivedAssets=2)
        for field in ('officialImagesBundleSha256', 'derivedKinds', 'derivedCss'):
            asset.pop(field)
        legacy['localStaticPilot']['derivedImages'] = 2
        for field in ('derivedKinds', 'derivedCss'):
            legacy['localStaticPilot'].pop(field)
        legacy['directSourceRetention']['packages'] = legacy['derivedPresentation']['packages']
        legacy['directSourceRetention'].pop('localizedImagePresentationPackages')
        self.check(legacy)

    def test_different_used_localizations_preserve_exact_two_header_frames(self):
        value = fixture()
        self.assertNotEqual(value['privateReview']['assetDecodeAudit']['derivedImages'],
                            value['localStaticPilot']['derivedImages'])
        self.check(value)

    def test_bundle_retention_and_asset_audit_hashes_are_bound(self):
        changes = [
            (('derivedImageLocalization', 'sourceBundleSha256'), '0' * 64),
            (('derivedImageLocalization', 'retainedPackage', 'sourceSha256'), '0' * 64),
            (('directSourceRetention', 'localizedImagePresentationPackages'), 0),
            (('privateReview', 'assetDecodeAudit', 'officialImagesBundleSha256'), '0' * 64),
            (('privateReview', 'assetDecodeAudit', 'assemblySha256'), '0' * 64),
            (('privateReview', 'assetDecodeAudit', 'reviewSha256'), '0' * 64),
            (('derivedImageLocalization', 'assetAuditBindings', 'extended', 'assemblySha256'), '0' * 64),
            (('derivedImageLocalization', 'assetAuditBindings', 'extended', 'reviewSha256'), '0' * 64),
            (('derivedImageLocalization', 'assetAuditBindings', 'extended', 'officialImagesBundleSha256'), '0' * 64)]
        for path, replacement in changes:
            with self.subTest(path=path):
                value = copy.deepcopy(fixture()); set_value(value, path, replacement)
                with self.assertRaises(AssertionError): self.check(value)

    def test_derivative_partition_cannot_count_images_as_headers_or_css(self):
        changes = [
            (('derivedPresentation', 'derivedImages'), 4),
            (('localStaticPilot', 'derivedKinds', 'static-rendered-frame'), 3),
            (('derivedImageLocalization', 'base', 'localizedImages'), 2),
            (('derivedImageLocalization', 'extended', 'derivedCss'), 1),
            (('privateReview', 'assetDecodeAudit', 'derivedAssets'), 6),
            (('derivedImageLocalization', 'extended', 'advertisingPlaceholders'), 2),
            (('derivedImageLocalization', 'base', 'pages'), True)]
        for path, replacement in changes:
            with self.subTest(path=path):
                value = copy.deepcopy(fixture()); set_value(value, path, replacement)
                with self.assertRaises(AssertionError): self.check(value)

    def test_pixel_and_original_resource_guarantees_are_required(self):
        changes = [
            (('derivedImageLocalization', 'pixelChecks', 'first', 'outsideChangedPixels'), 1),
            (('derivedImageLocalization', 'pixelChecks', 'first', 'outsideAlphaChangedPixels'), 1),
            (('derivedImageLocalization', 'pixelChecks', 'first', 'changedTextPixels'), 0),
            (('derivedImageLocalization', 'pixelChecks', 'first', 'maskedPixels'), 1),
            (('derivedImageLocalization', 'reviewedImages'), 3),
            (('derivedImageLocalization', 'originalAssetsPreserved', 'base', 'allPriorRawCaptureBytesAndIdentitiesPreserved'), False),
            (('derivedImageLocalization', 'originalAssetsPreserved', 'extended', 'originalNonCssAssetBytesUnchanged'), False),
            (('derivedImageLocalization', 'originalAssetsPreserved', 'base', 'previousRawCaptures'), 3)]
        for path, replacement in changes:
            with self.subTest(path=path):
                value = copy.deepcopy(fixture()); set_value(value, path, replacement)
                with self.assertRaises(AssertionError): self.check(value)

    def test_control_cannot_claim_changed_text_or_different_review(self):
        changes = [
            (('derivedImageLocalization', 'htmlTextChanged'), True),
            (('derivedImageLocalization', 'extended', 'htmlTextChanged'), True),
            (('derivedImageLocalization', 'controlTextPreservation', 'finalReviewSha256'), '0' * 64),
            (('derivedImageLocalization', 'controlTextPreservation', 'officialImagesBundleSha256'), '0' * 64),
            (('derivedImageLocalization', 'controlTextPreservation', 'originalEditorialNodes'), 11),
            (('derivedImageLocalization', 'controlTextPreservation', 'derivedHeaderLabelsCompared'), 80),
            (('derivedImageLocalization', 'controlTextPreservation', 'allOrderedTextAndTextAttributesPreserved'), False),
            (('derivedImageLocalization', 'controlTextPreservation', 'allOtherHtmlBytesPreserved'), False)]
        for path, replacement in changes:
            with self.subTest(path=path):
                value = copy.deepcopy(fixture()); set_value(value, path, replacement)
                with self.assertRaises(AssertionError): self.check(value)

    def test_explicit_inside_text_alpha_count_is_bounded_and_outside_alpha_stays_fixed(self):
        for count in (0,7,8):
            value=fixture()
            value['derivedImageLocalization']['pixelChecks']['first']['insideAlphaChangedPixels']=count
            self.check(value)
        for count in (-1,9,11,True,'1',1.0):
            with self.subTest(count=count):
                value=fixture()
                value['derivedImageLocalization']['pixelChecks']['first']['insideAlphaChangedPixels']=count
                with self.assertRaises(AssertionError):self.check(value)
        value=fixture()
        value['derivedImageLocalization']['pixelChecks']['first'].update(insideAlphaChangedPixels=1,outsideAlphaChangedPixels=1)
        with self.assertRaises(AssertionError):self.check(value)

    def test_localized_counts_cannot_omit_their_evidence(self):
        value = fixture(); value.pop('derivedImageLocalization')
        with self.assertRaises(AssertionError): self.check(value)


if __name__ == '__main__': unittest.main()
