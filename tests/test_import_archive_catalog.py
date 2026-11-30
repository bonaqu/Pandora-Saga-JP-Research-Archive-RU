import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from archive_catalog import validate_catalog,build_catalog
from html import escape
class CatalogTest(unittest.TestCase):
    def fixture(self):
        h='a'*64
        data={'version':1,'status':'local-archive-catalog-only','reviewSha256':h,'pages':[{'id':'1'*24,'title':'Русский <текст>','scope':'example.jp/','capture':'20100101000000','status':'translated','limited':False,'placeholders':2}]}
        assembly={'formats':{'html':1},'privateReview':{'appliedHtml':1,'navigation':{'archiveSha256':h},'visual':{'placeholderImages':2},'workload':{}}}
        return data,assembly
    def test_exact_metadata(self):
        d,a=self.fixture()
        self.assertTrue(validate_catalog(d,a)[0])
        out={}
        build_catalog(d,a,out.__setitem__,lambda t,b:b,escape)
        self.assertIn('Русский &lt;текст&gt;',out['archive-catalog.html'])
        self.assertIn('private-review.html#page='+'1'*24,out['archive-catalog.html'])
    def test_duplicate_or_extra_data(self):
        d,a=self.fixture();d['pages']*=2
        with self.assertRaises(ValueError):validate_catalog(d,a)
        d,a=self.fixture();d['pages'][0]['html']='private body'
        with self.assertRaises(ValueError):validate_catalog(d,a)
    def test_mismatch_and_old_release(self):
        d,a=self.fixture();d['pages'][0]['placeholders']=3
        with self.assertRaises(ValueError):validate_catalog(d,a)
        d['reviewSha256']='b'*64
        self.assertFalse(validate_catalog(d,a)[0])
