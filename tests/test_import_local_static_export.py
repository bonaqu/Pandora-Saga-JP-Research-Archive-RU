import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from export_local_static import ALGORITHM, PIN, OID, digest, validate, export

SOURCE = 'a' * 64


def fixture():
    data = b'\x30\x20' + OID + b'fixture'
    manifest = {'version': 1, 'storage': 'authenticated-encrypted-local-static', 'sourceSha256': SOURCE,
                'packageName': f'local-static-{SOURCE}.zip', 'algorithm': ALGORITHM, 'recipientSha256': PIN,
                'ciphertextSha256': digest(data), 'ciphertextBytes': len(data), 'zipSha256': 'b' * 64,
                'parts': [{'file': 'package.cms.part0000', 'bytes': len(data), 'sha256': digest(data)}]}
    return {'manifest.json': json.dumps(manifest).encode(), 'package.cms.part0000': data}


class LocalStaticExportTests(unittest.TestCase):
    def check(self, files):
        return validate(SOURCE, files, lambda name, limit: files[name], lambda name, data: None)

    def test_inventory(self):
        self.assertEqual(self.check(fixture())['parts'], 1)
        files = fixture()
        files['unexpected'] = b'plaintext'
        with self.assertRaises(ValueError):
            self.check(files)

    def test_tampering(self):
        files = fixture()
        files['package.cms.part0000'] += b'x'
        with self.assertRaises(ValueError):
            self.check(files)

    def test_recipient(self):
        files = fixture()
        m = json.loads(files['manifest.json'])
        m['recipientSha256'] = 'c' * 64
        files['manifest.json'] = json.dumps(m).encode()
        with self.assertRaises(ValueError):
            self.check(files)

    def test_export_and_expected(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / 'repo'
            folder = repo / 'local-static' / ('source-' + SOURCE)
            folder.mkdir(parents=True)
            for name, data in fixture().items():
                (folder / name).write_bytes(data)
            def git(*args):
                subprocess.run(['git', '-C', str(repo), *args], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            git('init'); git('add', '.'); git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-m', 'fixture')
            out = Path(td) / 'export.zip'
            index = export(repo, 'HEAD', out, {'sourceSha256': SOURCE, 'supplementSha256': 'b' * 64})
            self.assertEqual(index['status'], 'encrypted-local-static-only')
            with ZipFile(out) as z:
                self.assertEqual(len(z.namelist()), 3)
            bad = Path(td) / 'bad.zip'
            with self.assertRaises(ValueError):
                export(repo, 'HEAD', bad, {'sourceSha256': SOURCE, 'supplementSha256': 'c' * 64})
            self.assertFalse(bad.exists())


if __name__ == '__main__':
    unittest.main()
