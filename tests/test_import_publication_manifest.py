import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from publication_manifest import BASE_FILES,build_manifest,digest,verify_publication

def fixture():
    files={p:b'fixture' for p in BASE_FILES}
    entry={'sourceId':'7','review':'full-ru-reviewed','translationMethod':'editorial',
           'file':'example/index.html','assets':['example/style.css']}
    files['localization-index.json']=json.dumps({'version':1,'pages':[entry]}).encode()
    files.update({'localized/7.html':b'wrapper','local-content/example/index.html':b'html',
                  'local-content/example/style.css':b'css'})
    return files

def release(files):
    files['publication-manifest.json']=build_manifest(files.__getitem__,'abc')
    return {'commit':'abc','localizedPages':1,
            'publicationManifestSha256':digest(files['publication-manifest.json'])}

class PublicationManifestTests(unittest.TestCase):
    def test_roundtrip(self):
        files=fixture(); r=release(files)
        self.assertEqual(verify_publication(files.__getitem__,r)['localizedPages'],1)
        self.assertEqual(build_manifest(files.__getitem__,'abc'),files['publication-manifest.json'])
    def test_corrupted_asset_or_page(self):
        for path in ('localized/7.html','local-content/example/style.css','private-review.js','reader-cloud.js','reader-release/manifest.json'):
            files=fixture();r=release(files);files[path]+=b'changed'
            with self.assertRaisesRegex(ValueError,'SHA-256'):
                verify_publication(files.__getitem__,r)
    def test_manifest_and_count(self):
        files=fixture();r=release(files)
        with self.assertRaisesRegex(ValueError,'count'):
            verify_publication(files.__getitem__,{**r,'localizedPages':2})
        files['publication-manifest.json']+=b' '
        with self.assertRaisesRegex(ValueError,'manifest SHA-256'):
            verify_publication(files.__getitem__,r)
    def test_path_and_duplicate_id(self):
        for bad in ('../key.pem','example/../index.html','//example.org/file.html','https://example.org/a.html'):
            files=fixture();idx=json.loads(files['localization-index.json']);idx['pages'][0]['file']=bad
            files['localization-index.json']=json.dumps(idx).encode()
            with self.assertRaises(ValueError):build_manifest(files.__getitem__,'abc')
        files=fixture();idx=json.loads(files['localization-index.json']);idx['pages']*=2
        files['localization-index.json']=json.dumps(idx).encode()
        with self.assertRaises(ValueError):build_manifest(files.__getitem__,'abc')
    def test_omitted_file_even_if_manifest_rehashed(self):
        files=fixture();r=release(files);m=json.loads(files['publication-manifest.json'])
        m['files']=[f for f in m['files'] if f['path']!='localized/7.html']
        files['publication-manifest.json']=json.dumps(m).encode()
        r['publicationManifestSha256']=digest(files['publication-manifest.json'])
        with self.assertRaisesRegex(ValueError,'inventory'):
            verify_publication(files.__getitem__,r)
