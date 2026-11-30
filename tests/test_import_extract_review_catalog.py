import json,sys,tempfile,unittest,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from extract_review_catalog import extract,digest

class ExtractCatalogTest(unittest.TestCase):
    def fixture(self,tmp,wrong_hash=False,extra=False):
        path='raw_import/test--123/clean/pages/'+'1'*24+'.html'
        body=b'<html><body><h1>Title</h1><p>Not public article body</p></body></html>'
        row={'path':path,'outputSha256':'a'*64 if wrong_hash else digest(body),'title':'','url':'https://example.jp/','scope':'example.jp/','capture':'20100101000000','status':'translated','visual':{'placeholderImages':0}}
        p=Path(tmp)/'review.zip'
        with zipfile.ZipFile(p,'w') as z:
            z.writestr(path,body)
            if extra:z.writestr(path.replace('1'*24,'2'*24),body)
            z.writestr('review-manifest.json',json.dumps({'version':1,'status':'private-review-only','pages':[row]}))
        a={'formats':{'html':1},'privateReview':{'appliedHtml':1,'navigation':{'archiveSha256':digest(p.read_bytes())},'visual':{'placeholderImages':0},'workload':{}}}
        return p,a
    def test_extract_only_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            p,a=self.fixture(tmp);d=extract(p,a)
            self.assertEqual(d['pages'][0]['title'],'Title')
            self.assertNotIn('Not public article body',json.dumps(d))
            a['privateReview']['navigation']['archiveSha256']='a'*64
            with self.assertRaisesRegex(ValueError,'current assembly'):extract(p,a)
    def test_reject_page_hash_and_inventory(self):
        for bad,extra in [(True,False),(False,True)]:
            with tempfile.TemporaryDirectory() as tmp:
                p,a=self.fixture(tmp,bad,extra)
                with self.assertRaises(ValueError):extract(p,a)
