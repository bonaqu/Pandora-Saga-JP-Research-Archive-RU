import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from dom_translation import packet,apply
from restore_editorial import restore,sha

class EditorialRestoreTest(unittest.TestCase):
    def test_exact_restore_and_changed_source_rejected(self):
        with TemporaryDirectory() as td:
            p=Path(td)
            pid="a"*24
            original=b"archive capture"
            clean='<html lang="ja"><body><p>日本語</p></body></html>'.encode()
            src=p/"clean.html";src.write_bytes(clean)
            pack=packet(src);pack["entries"][0]["ru"]="Русский текст"
            expected=p/"expected.html";apply(src,pack,expected)
            overlay=p/"overlay.zip"
            with ZipFile(overlay,"w") as z:
                z.writestr("translations.json",json.dumps({"version":1,"pages":[{"id":pid,"sourceRun":"1","cleanSha256":sha(clean),"ru":["Русский текст"]}]}))
            manifest=p/"manifest.json"
            manifest.write_text(json.dumps({"version":1,"storage":"authenticated-encrypted-editorial-packets","sourceRun":"1","zipSha256":sha(overlay.read_bytes()),"pages":[{"id":pid,"sourceRun":"1","rawSha256":sha(original),"cleanSha256":sha(clean),"translatedSha256":sha(expected.read_bytes()),"nodes":1}]}))
            source=p/"source.zip"
            def write_source(content):
                with ZipFile(source,"w") as z:
                    z.writestr("raw_import/example/raw/"+pid+".bin",original)
                    z.writestr("raw_import/example/clean/pages/"+pid+".html",content)
            write_source(clean)
            self.assertEqual(restore(source,overlay,manifest,p/"review"),1)
            self.assertEqual((p/"review"/(pid+".html")).read_bytes(),expected.read_bytes())
            with self.assertRaises(ValueError):
                restore(source,overlay,manifest,p/"review")
            write_source(clean+b" ")
            with self.assertRaises(ValueError):
                restore(source,overlay,manifest,p/"changed")
            self.assertFalse((p/"changed").exists())

if __name__=="__main__":
    unittest.main()
