"""Release gates distinguish translated header images from rendered originals."""
import copy
import unittest

from test_import_image_localization_metadata import checker, fixture, set_value


def localized_fixture(mixed=False):
    value = fixture()
    source = '9' * 64
    count = 1 if mixed else 2
    kind = 'mixed-static-and-localized-headers' if mixed else 'localized-header-image'
    retained = {'kind': 'localized-official-header-presentation', 'sourceSha256': source,
                'manifest': 'raw-wayback-dump/direct-sources/source-' + source + '/manifest.json',
                'ciphertextSha256': '6' * 64, 'ciphertextBytes': 100, 'encryptedParts': 1}
    value['directSourceRetention']['packages'].append(retained)
    value['directSourceRetention']['localizedHeaderPresentationPackages'] = 1
    header = value['derivedPresentation']
    header.update(version=2, status='verified-header-presentation-only', derivedKinds={})
    for mode in ('base', 'extended'):
        counts = value['derivedImageLocalization']['derivedKinds'][mode]
        counts.pop('static-rendered-frame')
        counts['localized-header-image'] = count
        if mixed:
            counts['static-rendered-frame'] = 1
        header['derivedKinds'][mode] = {k: v for k, v in counts.items()
                                       if k in ('static-rendered-frame', 'localized-header-image')}
        header[mode].update(kind=kind, localizationBundleSha256=source,
                            reviewedLocalizedImages=2, localizedPages=1 if mixed else 2)
    asset = value['privateReview']['assetDecodeAudit']
    asset['officialHeaderLocalizationBundleSha256'] = source
    control = value['derivedImageLocalization']['controlTextPreservation']
    control['officialHeaderLocalizationBundleSha256'] = source
    value['derivedHeaderLocalization'] = {
        'version': 1, 'status': 'verified-separate-russian-header-presentation',
        'sourceBundleSha256': source, 'sourceHeaderBundleSha256': '7' * 64,
        'retainedPackage': retained, 'presentationModuleSha256': '5' * 64,
        'reviewedImages': 2,
        'pixelChecks': {name: {'maskedPixels': 10, 'outsidePixels': 20, 'changedTextPixels': 8,
                               'outsideChangedPixels': 0, 'outsideAlphaChangedPixels': 0}
                        for name in ('header2010', 'header2013')},
        'derivedKinds': copy.deepcopy(header['derivedKinds']),
        'assetAuditBindings': {mode: {
            'assemblySha256': value['privateArchiveSha256'] if mode == 'base' else value['localStaticPilot']['assemblySha256'],
            'reviewSha256': value['privateReview']['navigation']['archiveSha256'] if mode == 'base' else value['localStaticPilot']['reviewSha256'],
            'officialHeaderLocalizationBundleSha256': source} for mode in ('base', 'extended')},
        'historicalTextChanged': False, 'sourceHeaderFramesPreservedInBundle': True,
        'controlTextPreservation': control, 'note': 'Verified lettering inside separate PNG derivatives.'}
    return value


class HeaderLocalizationMetadataTests(unittest.TestCase):
    def setUp(self):
        self.check = checker()

    def test_two_localized_headers_are_not_counted_as_static_frames(self):
        value = localized_fixture()
        self.assertNotIn('static-rendered-frame', value['privateReview']['assetDecodeAudit']['derivedKinds'])
        self.check(value)

    def test_one_static_and_one_localized_header_remain_distinct(self):
        self.check(localized_fixture(mixed=True))

    def test_localized_counts_require_bound_source_and_retention_evidence(self):
        mutations = [
            (('derivedHeaderLocalization', 'sourceBundleSha256'), '0' * 64),
            (('derivedHeaderLocalization', 'sourceHeaderBundleSha256'), '0' * 64),
            (('directSourceRetention', 'localizedHeaderPresentationPackages'), 0),
            (('privateReview', 'assetDecodeAudit', 'officialHeaderLocalizationBundleSha256'), '0' * 64),
            (('derivedHeaderLocalization', 'assetAuditBindings', 'extended', 'reviewSha256'), '0' * 64),
            (('derivedHeaderLocalization', 'assetAuditBindings', 'extended', 'officialHeaderLocalizationBundleSha256'), '0' * 64),
            (('derivedHeaderLocalization', 'presentationModuleSha256'), 'not-a-hash'),
            (('derivedPresentation', 'base', 'kind'), 'static-rendered-frame'),
            (('derivedPresentation', 'extended', 'localizedPages'), 3),
            (('derivedPresentation', 'extended', 'localizedPages'), True),
            (('derivedHeaderLocalization', 'historicalTextChanged'), True),
            (('derivedHeaderLocalization', 'sourceHeaderFramesPreservedInBundle'), False),
        ]
        for path, replacement in mutations:
            with self.subTest(path=path):
                value = localized_fixture(); set_value(value, path, replacement)
                with self.assertRaises(AssertionError): self.check(value)

    def test_header_counts_cannot_hide_missing_proof_or_masquerade_as_originals(self):
        value = localized_fixture(); value.pop('derivedHeaderLocalization')
        with self.assertRaises(AssertionError): self.check(value)
        value = localized_fixture(); value['derivedPresentation'].update(version=1, status='static-derived-presentation-only')
        with self.assertRaises(AssertionError): self.check(value)
        value = localized_fixture(); value['derivedPresentation']['derivedImages'] = 4
        with self.assertRaises(AssertionError): self.check(value)

    def test_protected_pixels_and_exact_control_binding_are_required(self):
        mutations = [
            (('derivedHeaderLocalization', 'pixelChecks', 'header2010', 'outsideChangedPixels'), 1),
            (('derivedHeaderLocalization', 'pixelChecks', 'header2010', 'outsideAlphaChangedPixels'), 1),
            (('derivedHeaderLocalization', 'pixelChecks', 'header2010', 'changedTextPixels'), 0),
            (('derivedHeaderLocalization', 'pixelChecks', 'header2010', 'maskedPixels'), 1),
            (('derivedHeaderLocalization', 'reviewedImages'), 3),
            (('derivedHeaderLocalization', 'controlTextPreservation', 'officialHeaderLocalizationBundleSha256'), '0' * 64),
        ]
        for path, replacement in mutations:
            with self.subTest(path=path):
                value = localized_fixture(); set_value(value, path, replacement)
                with self.assertRaises(AssertionError): self.check(value)


if __name__ == '__main__': unittest.main()
