import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from dom_translation import packet,apply,rebase_packet
from restore_editorial import restore,sha

class EditorialRestoreTest(unittest.TestCase):
    def test_double_cr_requires_explicit_review(self):
        with TemporaryDirectory() as td:
            p=Path(td);old=p/"old.html";new=p/"new.html"
            old.write_bytes('<html><body><p>日本語\r\r\n文字</p></body></html>'.encode())
            new.write_bytes(old.read_bytes().replace(b'\r\r\n',b'\r\n'))
            prior=packet(old);prior["entries"][0]["ru"]="Русский текст"
            with self.assertRaises(ValueError):rebase_packet(prior,new)
            result=rebase_packet(prior,new,allow_double_cr=True)
            self.assertEqual(result["entries"][0]["ru"],"Русский текст")
            new.write_bytes(new.read_bytes().replace("文字".encode(),"別字".encode()))
            with self.assertRaises(ValueError):rebase_packet(prior,new,allow_double_cr=True)
    def test_rebase_line_endings_only(self):
        with TemporaryDirectory() as td:
            p=Path(td)
            old=p/"old.html";new=p/"new.html";dest=p/"out.html"
            old.write_bytes('<html lang="ja"><body><p>日本語\r\n文字</p></body></html>'.encode())
            new.write_bytes(old.read_bytes().replace(b'\r\n',b'\n'))
            prior=packet(old);prior["entries"][0]["ru"]="Русский текст"
            rebased=rebase_packet(prior,new)
            self.assertNotEqual(prior["sha256"],rebased["sha256"])
            self.assertEqual(rebased["sha256"],sha(new.read_bytes()))
            apply(new,rebased,dest)
            self.assertIn("Русский текст",dest.read_text())
            new.write_bytes(new.read_bytes().replace("文字".encode(),"別字".encode()))
            with self.assertRaises(ValueError):rebase_packet(prior,new)
            new.write_bytes(old.read_bytes().replace(b'\r\n',b' '))
            with self.assertRaises(ValueError):rebase_packet(prior,new)
            prior["entries"][0]["ru"]=None
            new.write_bytes(old.read_bytes())
            with self.assertRaises(ValueError):rebase_packet(prior,new)
    def test_compact_overlay_retained_japanese(self):
        with TemporaryDirectory() as td:
            p=Path(td);pid="b"*24
            original=b"archive capture";clean='<html lang="ja"><body><p>日本語</p></body></html>'.encode()
            src=p/"clean.html";src.write_bytes(clean)
            pack=packet(src);pack["entries"][0].update(ru="Название (日本語)",retainJapanese=True)
            expected=p/"expected.html";apply(src,pack,expected)
            overlay=p/"overlay.zip";manifest=p/"manifest.json";source=p/"source.zip"
            with ZipFile(source,"w") as z:
                z.writestr("raw_import/example/raw/"+pid+".bin",original)
                z.writestr("raw_import/example/clean/pages/"+pid+".html",clean)
            def write_overlay(retained):
                with ZipFile(overlay,"w") as z:
                    z.writestr(pid+".json",json.dumps({"version":1,"format":"ordered-ru-nodes-v1","id":pid,"sourceRun":"1","cleanSha256":sha(clean),"ru":["Название (日本語)"],"retainJapanese":retained}))
                manifest.write_text(json.dumps({"version":1,"format":"ordered-ru-nodes-v1","storage":"authenticated-encrypted-editorial-packets","sourceRun":"1","zipSha256":sha(overlay.read_bytes()),"pages":[{"id":pid,"sourceRun":"1","rawSha256":sha(original),"cleanSha256":sha(clean),"translatedSha256":sha(expected.read_bytes()),"nodes":1,"retainedJapaneseNameNodes":1}]}))
            write_overlay([0])
            self.assertEqual(restore(source,overlay,manifest,p/"review"),1)
            self.assertEqual((p/"review"/(pid+".html")).read_bytes(),expected.read_bytes())
            for bad in ([1],[0,0],[],[True]):
                write_overlay(bad)
                with self.assertRaises(ValueError):restore(source,overlay,manifest,p/"invalid")
                self.assertFalse((p/"invalid").exists())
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
