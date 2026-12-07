"""Bind late-header and retained-template evidence without replacing R50 gates."""
import copy
import unittest

from test_import_header_localization_metadata import localized_fixture
from test_import_image_localization_metadata import checker, set_value


def late_fixture(header=True, styles=True):
    value = localized_fixture()
    value['formats']['html'] = 4
    value['privateReview']['officialHtmlTotal'] = 3
    asset = value['privateReview']['assetDecodeAudit']
    pilot = value['localStaticPilot']
    control = value['derivedMediaPresentation']['controlTextPreservation']
    control.update(version=3 if header or styles else 2, html=4)
    hashes = {mode: {
        'assemblySha256': value['privateArchiveSha256'] if mode == 'base' else pilot['assemblySha256'],
        'reviewSha256': value['privateReview']['navigation']['archiveSha256'] if mode == 'base' else pilot['reviewSha256']}
        for mode in ('base', 'extended')}
    if header:
        source, original = '0' * 64, '4' * 64
        retained = {'kind': 'localized-official-header-presentation', 'sourceSha256': source,
                    'manifest': 'raw-wayback-dump/direct-sources/source-' + source + '/manifest.json',
                    'ciphertextSha256': '3' * 64, 'ciphertextBytes': 100, 'encryptedParts': 1}
        value['directSourceRetention']['packages'].append(copy.deepcopy(retained))
        value['directSourceRetention']['localizedHeaderPresentationPackages'] = 2
        asset['officialHeader2020BundleSha256'] = source
        for row in (asset, pilot):
            row['derivedKinds']['localized-header-image'] += 1
            row['derivedImages'] += 1
        asset['derivedAssets'] += 1
        control.update(officialHeader2020BundleSha256=source,
                       header2020PagesWithExactReinsertion=1,
                       derivedHeader2020LabelsCompared=39, header2020AssetsVerified=1)
        value['derivedHeader2020'] = {
            'version': 1, 'status': 'verified-separate-russian-2020-header-presentation',
            'sourceBundleSha256': source, 'sourceHeaderBundleSha256': original,
            'retainedPackage': retained, 'presentationModuleSha256': '5' * 64,
            'reviewedImages': 1, 'derivedImages': 1,
            'pixelCheck': {'maskedPixels': 20, 'outsidePixels': 900 * 300 - 20,
                           'changedTextPixels': 8, 'outsideChangedPixels': 0,
                           'outsideAlphaChangedPixels': 0},
            **{mode: {'kind': 'localized-header-image', 'variant': '2020',
                      'sourceBundleSha256': original, 'localizationBundleSha256': source,
                      'reviewedLocalizedImages': 1, 'pages': 1, 'localizedPages': 1,
                      'addedRussianLabels': 39, 'unavailableLinks': 21,
                      'accountActionsDisabled': 7, 'externalActionsDisabled': 1}
               for mode in ('base', 'extended')},
            'assetAuditBindings': {mode: {**hashes[mode], 'officialHeader2020BundleSha256': source}
                                   for mode in ('base', 'extended')},
            'historicalTextChanged': False, 'sourceHeaderFramesPreservedInBundle': True,
            'controlTextPreservation': control, 'note': 'One separately bound synthetic 900x300 header.'}
    if styles:
        baselines = {mode: value['sourcePreservation'][mode]['previousAssemblySha256']
                     for mode in ('base', 'extended')}
        value['baselineVerification'] = {mode: {'assemblySha256': digest} for mode, digest in baselines.items()}
        asset['officialStyleBaselineAssemblySha256'] = baselines['base']
        summaries = {}
        for mode, row, count in (('base', asset, 2), ('extended', pilot, 3)):
            row['derivedKinds']['retained-official-template-css'] = count
            row['derivedCss'] += count
            summaries[mode] = {'baselineAssemblySha256': baselines[mode], 'baselineVariant': mode,
                               'pages': 2, 'derivedCssAssets': count, 'localizedDependencyAssets': 1,
                               'sourceCapturesChanged': False, 'htmlTextChanged': False}
        asset['derivedAssets'] += summaries['base']['derivedCssAssets']
        control.update(officialStyleBaselineAssemblySha256=baselines['extended'],
                       retainedStylePagesReproduced=2, retainedStyleAssetsVerified=3)
        value['retainedOfficialStyles'] = {
            'version': 1, 'status': 'verified-retained-official-template-styles',
            'presentationModuleSha256': '6' * 64, **summaries,
            'assetAuditBindings': {mode: {**hashes[mode], 'officialStyleBaselineAssemblySha256': baselines[mode]}
                                   for mode in ('base', 'extended')},
            'sourceCapturesChanged': False, 'htmlTextChanged': False,
            'historicalPixelIdentityAtPageCaptureEstablished': False,
            'controlTextPreservation': control, 'note': 'Separate compatible CSS with original source bytes preserved.'}
    return value


class LatePresentationMetadataTests(unittest.TestCase):
    def setUp(self):
        self.check = checker()

    def rejected_changes(self, changes):
        for path, replacement in changes:
            with self.subTest(path=path, replacement=replacement):
                value = late_fixture()
                set_value(value, path, replacement)
                with self.assertRaises(AssertionError):
                    self.check(value)

    def test_old_localized_headers_and_independent_new_presentations_remain_valid(self):
        self.check(localized_fixture())
        self.check(localized_fixture(mixed=True))
        for header, styles in ((False, False), (True, False), (False, True), (True, True)):
            with self.subTest(header=header, styles=styles):
                self.check(late_fixture(header=header, styles=styles))

    def test_new_derivative_counts_cannot_omit_either_evidence(self):
        for field in ('derivedHeader2020', 'retainedOfficialStyles'):
            with self.subTest(field=field):
                value = late_fixture()
                value.pop(field)
                with self.assertRaises(AssertionError):
                    self.check(value)

    def test_2020_header_is_bound_to_distinct_retained_package(self):
        self.rejected_changes([
            (('derivedHeader2020', 'sourceBundleSha256'), '9' * 64),
            (('derivedHeader2020', 'sourceHeaderBundleSha256'), '8' * 64),
            (('derivedHeader2020', 'retainedPackage', 'sourceSha256'), '8' * 64),
            (('derivedHeader2020', 'retainedPackage', 'ciphertextSha256'), '8' * 64),
            (('derivedHeader2020', 'retainedPackage', 'manifest'), 'raw-wayback-dump/other/manifest.json'),
            (('directSourceRetention', 'localizedHeaderPresentationPackages'), 1),
            (('derivedHeader2020', 'presentationModuleSha256'), 'not-a-hash'),
        ])
        for action in ('remove', 'duplicate', 'wrong-kind'):
            with self.subTest(action=action):
                value = late_fixture()
                packages = value['directSourceRetention']['packages']
                if action == 'remove':
                    packages.pop()
                elif action == 'duplicate':
                    packages.append(copy.deepcopy(packages[-1]))
                else:
                    packages[-1]['kind'] = 'static-flash-presentation'
                with self.assertRaises(AssertionError):
                    self.check(value)

    def test_2020_protected_pixels_and_fixed_frame_area_are_required(self):
        pixel = ('derivedHeader2020', 'pixelCheck')
        self.rejected_changes([
            (pixel + ('outsideChangedPixels',), 1),
            (pixel + ('outsideAlphaChangedPixels',), 1),
            (pixel + ('changedTextPixels',), 0),
            (pixel + ('changedTextPixels',), 21),
            (pixel + ('changedTextPixels',), True),
            (pixel + ('maskedPixels',), 900 * 300),
            (pixel + ('outsidePixels',), 900 * 300 - 21),
            (pixel + ('maskedPixels',), -1),
        ])

    def test_2020_asset_audits_bind_each_actual_review_and_assembly(self):
        changes = [(('privateReview', 'assetDecodeAudit', 'officialHeader2020BundleSha256'), '8' * 64)]
        for mode in ('base', 'extended'):
            for field in ('assemblySha256', 'reviewSha256', 'officialHeader2020BundleSha256'):
                changes.append((('derivedHeader2020', 'assetAuditBindings', mode, field), '8' * 64))
        self.rejected_changes(changes)

    def test_2020_page_counts_and_control_replay_are_bound(self):
        changes = []
        for mode in ('base', 'extended'):
            for field, replacement in (('variant', '2013'), ('pages', 4), ('pages', True),
                                       ('localizedPages', 0), ('localizedPages', True),
                                       ('addedRussianLabels', 5), ('accountActionsDisabled', -1),
                                       ('externalActionsDisabled', True)):
                changes.append((('derivedHeader2020', mode, field), replacement))
        for field, replacement in (('version', 2), ('officialHeader2020BundleSha256', '8' * 64),
                                   ('header2020PagesWithExactReinsertion', 2),
                                   ('derivedHeader2020LabelsCompared', 38), ('header2020AssetsVerified', 2)):
            changes.append((('derivedHeader2020', 'controlTextPreservation', field), replacement))
        self.rejected_changes(changes)

    def test_2020_header_is_counted_once_and_separately_from_legacy_headers(self):
        self.rejected_changes([
            (('derivedHeader2020', 'derivedImages'), 2),
            (('derivedHeader2020', 'derivedImages'), True),
            (('derivedHeader2020', 'base', 'reviewedLocalizedImages'), True),
            (('derivedHeader2020', 'extended', 'reviewedLocalizedImages'), True),
            (('derivedPresentation', 'derivedImages'), 3),
            (('privateReview', 'assetDecodeAudit', 'derivedKinds', 'localized-header-image'), 4),
            (('localStaticPilot', 'derivedKinds', 'localized-header-image'), 2),
            (('privateReview', 'assetDecodeAudit', 'derivedImages'), 4),
            (('localStaticPilot', 'derivedImages'), 7),
        ])

    def test_presentation_guarantees_cannot_claim_modified_text_or_historical_pixel_identity(self):
        self.rejected_changes([
            (('derivedHeader2020', 'historicalTextChanged'), True),
            (('derivedHeader2020', 'sourceHeaderFramesPreservedInBundle'), False),
            (('retainedOfficialStyles', 'historicalPixelIdentityAtPageCaptureEstablished'), True),
        ])

    def test_retained_css_requires_exact_baseline_variant_and_audit_bindings(self):
        changes = [(('privateReview', 'assetDecodeAudit', 'officialStyleBaselineAssemblySha256'), '8' * 64),
                   (('retainedOfficialStyles', 'presentationModuleSha256'), 'not-a-hash')]
        for mode in ('base', 'extended'):
            changes.append((('retainedOfficialStyles', mode, 'baselineVariant'), 'extended' if mode == 'base' else 'base'))
            changes.append((('retainedOfficialStyles', mode, 'baselineAssemblySha256'), '8' * 64))
            changes.append((('baselineVerification', mode, 'assemblySha256'), '8' * 64))
            for field in ('assemblySha256', 'reviewSha256', 'officialStyleBaselineAssemblySha256'):
                changes.append((('retainedOfficialStyles', 'assetAuditBindings', mode, field), '8' * 64))
        self.rejected_changes(changes)

    def test_retained_css_source_and_text_preservation_cannot_be_relaxed(self):
        changes = []
        for prefix in (('retainedOfficialStyles',), ('retainedOfficialStyles', 'base'),
                       ('retainedOfficialStyles', 'extended')):
            for field in ('sourceCapturesChanged', 'htmlTextChanged'):
                changes.append((prefix + (field,), True))
        for field, replacement in (('officialStyleBaselineAssemblySha256', '8' * 64),
                                   ('retainedStylePagesReproduced', 1), ('retainedStyleAssetsVerified', 4),
                                   ('allOrderedTextAndTextAttributesPreserved', False),
                                   ('allOtherHtmlBytesPreserved', False)):
            changes.append((('retainedOfficialStyles', 'controlTextPreservation', field), replacement))
        self.rejected_changes(changes)

    def test_retained_css_counts_cannot_hide_extra_css_or_reclassify_images(self):
        changes = [
            (('privateReview', 'assetDecodeAudit', 'derivedKinds', 'retained-official-template-css'), 3),
            (('localStaticPilot', 'derivedKinds', 'retained-official-template-css'), 4),
            (('privateReview', 'assetDecodeAudit', 'derivedCss'), 4),
            (('localStaticPilot', 'derivedCss'), 6),
            (('privateReview', 'assetDecodeAudit', 'derivedAssets'), 9),
            (('derivedImageLocalization', 'base', 'derivedCss'), 3),
        ]
        for mode in ('base', 'extended'):
            for field, replacement in (('pages', 0), ('pages', 4), ('pages', True),
                                       ('derivedCssAssets', 0), ('derivedCssAssets', 4),
                                       ('derivedCssAssets', True), ('localizedDependencyAssets', 3),
                                       ('localizedDependencyAssets', -1)):
                changes.append((('retainedOfficialStyles', mode, field), replacement))
        self.rejected_changes(changes)


if __name__ == '__main__':
    unittest.main()
