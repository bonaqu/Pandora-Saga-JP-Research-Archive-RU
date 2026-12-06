import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from seal_direct_source import validate, sha, OID, PIN, ALGORITHM, MAX_TOTAL, CHUNK


class DirectSourceTests(unittest.TestCase):
    def fixture(self, folder):
        data = b'\x30\x20' + OID + b'\x00' * 40
        part = {'file': 'package.cms.part0000', 'bytes': len(data), 'sha256': sha(data)}
        m = {'version': 1, 'storage': 'authenticated-encrypted-direct-source',
             'kind': 'direct-archive-recovery', 'sourceSha256': 'a' * 64,
             'zipSha256': 'a' * 64, 'algorithm': ALGORITHM, 'recipientSha256': PIN,
             'ciphertextSha256': sha(data), 'ciphertextBytes': len(data), 'parts': [part]}
        (folder / part['file']).write_bytes(data)
        self.write(folder, m)
        return m

    def write(self, folder, m):
        (folder / 'manifest.json').write_text(json.dumps(m))

    def test_kinds_and_content_address_are_explicit(self):
        with TemporaryDirectory() as td:
            folder = Path(td);m = self.fixture(folder)
            self.assertEqual(validate(folder), m)
            m['kind'] = 'static-flash-presentation';self.write(folder, m)
            self.assertEqual(validate(folder)['kind'], 'static-flash-presentation')
            for change in ({'kind': 'cloud'}, {'sourceSha256': 'b' * 64}, {'runId': '123'},
                           {'recipientSha256': 'b' * 64}, {'algorithm': 'AES-CBC'}):
                self.write(folder, {**m, **change})
                with self.assertRaises(ValueError):validate(folder)

    def test_tamper_missing_extra_and_unsafe_parts_fail(self):
        with TemporaryDirectory() as td:
            folder = Path(td);m = self.fixture(folder)
            part = folder / 'package.cms.part0000';original = part.read_bytes()
            part.write_bytes(original[:-1] + b'x')
            with self.assertRaises(ValueError):validate(folder)
            part.write_bytes(original);(folder / 'unexpected.txt').write_text('unexpected')
            with self.assertRaises(ValueError):validate(folder)
            (folder / 'unexpected.txt').unlink();part.unlink()
            with self.assertRaises(ValueError):validate(folder)
            target = folder / 'elsewhere';target.write_bytes(original);part.symlink_to(target)
            with self.assertRaises(ValueError):validate(folder)

    def test_localized_images_remain_a_distinct_encrypted_source_kind(self):
        with TemporaryDirectory() as td:
            folder = Path(td);m = self.fixture(folder)
            m['kind'] = 'localized-official-image-presentation';self.write(folder, m)
            self.assertEqual(validate(folder), m)
            self.assertNotEqual(validate(folder)['kind'], 'direct-archive-recovery')
            self.assertNotEqual(validate(folder)['kind'], 'static-flash-presentation')
            self.write(folder, {**m, 'images': ['unpermitted-plaintext-payload']})
            with self.assertRaises(ValueError):validate(folder)

    def test_only_authenticated_cms_inventory_passes(self):
        with TemporaryDirectory() as td:
            folder = Path(td);m = self.fixture(folder)
            data = b'not authenticated CMS'
            (folder / 'package.cms.part0000').write_bytes(data)
            m.update(ciphertextSha256=sha(data), ciphertextBytes=len(data))
            m['parts'][0].update(bytes=len(data), sha256=sha(data))
            self.write(folder, m)
            with self.assertRaises(ValueError):validate(folder)

    def test_expanded_source_budget_still_rejects_excess_before_reading_parts(self):
        with TemporaryDirectory() as td:
            folder = Path(td);m = self.fixture(folder)
            self.write(folder, {**m, 'ciphertextBytes': MAX_TOTAL + 1})
            with self.assertRaisesRegex(ValueError, 'identity or encryption metadata'):validate(folder)
            self.write(folder, {**m, 'parts': m['parts'] * (MAX_TOTAL // CHUNK + 1)})
            with self.assertRaisesRegex(ValueError, 'part count'):validate(folder)


if __name__ == '__main__':
    unittest.main()
