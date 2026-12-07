import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from audit_official_terminology import audit, PATTERNS

class OfficialTerminologyAuditTests(unittest.TestCase):
    def archive(self, directory, body, corrupt=False):
        target=Path(directory)/'review.zip'
        cases=[('a'*24,'pandorasaga.com/','translated',body),
               ('b'*24,'fan.example/','translated','<p>опарыши</p>'),
               ('c'*24,'pandorasaga.com/','no-compatible-edition','<p>опарыши</p>')]
        pages=[]
        with ZipFile(target,'w') as archive:
            for ident,scope,status,html in cases:
                path='raw_import/test--12345678/clean/pages/'+ident+'.html'
                data=html.encode()
                archive.writestr(path,data)
                pages.append(dict(path=path,scope=scope,status=status,title='Test',
                                  capture='20101127133950',outputSha256='0'*64 if corrupt else hashlib.sha256(data).hexdigest()))
            archive.writestr('review-manifest.json',json.dumps({'version':1,'status':'private-review-only','pages':pages}))
        return target

    def test_inflected_rejected_variants(self):
        for key,text in [('slug','опарышами'),('green_fly','мясными мухами'),('jerboa','проворных крыс'),
                         ('blue_snake','ямкоголовой змеи'),('blue_snake','бит-вайперах'),
                         ('natural_recovery','Лекс натуралис'),('giant_slug','каррион-кроулеров')]:
            self.assertTrue(PATTERNS[key].search(text),text)
        for text in ['Слизень','Зелёная муха','Зубастый тушканчик','голубой змеи','Природное восстановление','Гигантский слизень','личинка']:
            self.assertFalse(any(p.search(text) for p in PATTERNS.values()),text)

    def test_official_text_and_attributes_only(self):
        html='<html><body><p>Удар ямкоголовой змеи.</p><img alt="мясные мухи"><input type="button" value="Лекс натуралис"><script>опарыши</script><style>.x{content:"опарыш"}</style><footer data-archive-credit="true">опарыши</footer></body></html>'
        with tempfile.TemporaryDirectory() as d:
            result=audit(self.archive(d,html))
            self.assertEqual(result['officialTranslatedPagesChecked'],1)
            self.assertEqual(result['suspectOccurrences'],3)
            self.assertEqual({r['rule'] for r in result['rows']},{'blue_snake','green_fly','natural_recovery'})
            self.assertEqual(result['suspectPages'],1)
            self.assertEqual(result['status'],'manual-review-required')

    def test_clean_and_tampered_archives(self):
        with tempfile.TemporaryDirectory() as d:
            result=audit(self.archive(d,'<p>Голубая змея</p>'))
            self.assertEqual(result['status'],'no-known-rejected-variants-found')
            self.assertEqual(result['rows'],[])
            with self.assertRaises(ValueError):
                audit(self.archive(d,'<p>Голубая змея</p>',corrupt=True))
if __name__=='__main__':unittest.main()
