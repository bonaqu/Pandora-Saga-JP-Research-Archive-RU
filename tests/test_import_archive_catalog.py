import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from archive_catalog import validate_catalog,build_catalog,official_route,title_index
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

    def test_public_official_route_and_section(self):
        d,a=self.fixture();d['version']=2;r=d['pages'][0];r['scope']='pandorasaga.com/';r['officialRoute']='http://pandorasaga.com/gamedata/gamedata1_1.html'
        self.assertTrue(validate_catalog(d,a)[0]);out={}
        sources=[{'url':'https://pandorasaga.com/gamedata/gamedata1_1.html','ru':'Расы'}]
        build_catalog(d,a,out.__setitem__,lambda t,b:b,escape,sources)
        self.assertIn('Расы',out['archive-catalog.html'])
        self.assertIn('data-section="gamedata"',out['archive-catalog.html'])
        self.assertIn(r['officialRoute'],out['archive-catalog.html'])
        for bad in ('https://evil.invalid/gamedata/gamedata1_1.html','https://pandorasaga.com/account/login','https://pandorasaga.com/top/information_detail.action?id=1&token=secret','https://pandorasaga.com/community/fansite_list.action?page=1#x','https://pandorasaga.com/gamedata/../private.html'):
            self.assertEqual(official_route(bad),'')
        r['limited']=True
        with self.assertRaises(ValueError):validate_catalog(d,a)
    def test_ambiguous_source_title_not_guessed(self):
        d,a=self.fixture();d['version']=2;r=d['pages'][0];r['scope']='pandorasaga.com/';r['officialRoute']='https://pandorasaga.com/gamedata/gamedata1_1.html'
        out={};sources=[{'url':r['officialRoute'],'ru':'A'},{'url':r['officialRoute'].replace('https:','http:'),'ru':'B'}]
        build_catalog(d,a,out.__setitem__,lambda t,b:b,escape,sources)
        self.assertIn('Русский &lt;текст&gt;',out['archive-catalog.html'])
