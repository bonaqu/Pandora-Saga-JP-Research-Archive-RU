import hashlib,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from archive_catalog import validate_catalog,build_catalog,official_route,title_index,reader_site_groups,section_of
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

    def site_row(self,url,scope,placeholders=0,limited=False,status='translated'):
        return {'id':hashlib.sha256(url.encode()).hexdigest()[:24],
                'title':'Страница','scope':scope,'capture':'20100101000000',
                'status':status,'limited':limited,'placeholders':placeholders}

    def chosen_entry(self,rows):
        return reader_site_groups({'pages':rows})[0][1][0]

    def test_site_home_precedes_better_illustrated_deep_page(self):
        scope='example.blog.jp/account/'
        article=self.site_row('http://example.blog.jp/account/archives/2010.html',scope)
        root=self.site_row('https://example.blog.jp/account',scope,placeholders=30)
        query=self.site_row('https://example.blog.jp/account/?page=2',scope)
        other_account=self.site_row('https://example.blog.jp/account-other/',scope)
        chosen=self.chosen_entry([article,query,other_account,root])
        self.assertEqual(chosen['id'],root['id'])
        self.assertEqual(set(chosen),{'id','scope','name','count','translated','limited','entry'})

    def test_index_home_and_unavailable_home_fallback(self):
        scope='clan.example.jp/members/'
        article=self.site_row('http://clan.example.jp/members/rules.html',scope)
        index=self.site_row('https://clan.example.jp/members/index.html',scope,placeholders=10)
        root=self.site_row('http://clan.example.jp/members/',scope,placeholders=20)
        self.assertEqual(self.chosen_entry([article,index])['id'],index['id'])
        self.assertEqual(self.chosen_entry([article,index,root])['id'],root['id'])
        root['limited']=True
        self.assertEqual(self.chosen_entry([article,root])['id'],article['id'])
        root['limited']=False;root['status']='no-compatible-edition'
        self.assertEqual(self.chosen_entry([article,root])['id'],article['id'])
        self.assertEqual(self.chosen_entry([article])['id'],article['id'])

    def test_official_entry_keeps_working_sitemap_preference(self):
        scope='pandorasaga.com/'
        root=self.site_row('http://pandorasaga.com/',scope)
        guide=self.site_row('http://pandorasaga.com/beginner/beginner1_1.html',scope)
        sitemap=self.site_row('http://pandorasaga.com/support/support6_1.html',scope,placeholders=10)
        for row,url in ((root,'http://pandorasaga.com/'),(guide,'http://pandorasaga.com/beginner/beginner1_1.html'),(sitemap,'http://pandorasaga.com/support/support6_1.html')):
            row['officialRoute']=url
        self.assertEqual(self.chosen_entry([root,guide,sitemap])['id'],sitemap['id'])
        self.assertEqual(self.chosen_entry([root,guide])['id'],guide['id'])

    def test_retained_official_home_precedes_sitemap_without_using_splash_or_query(self):
        scope='pandorasaga.com/'
        homepage=self.site_row('https://pandorasaga.com/index.action',scope,placeholders=40)
        homepage['officialRoute']='https://pandorasaga.com/index.action'
        sitemap=self.site_row('http://pandorasaga.com/support/support6_1.html',scope)
        sitemap['officialRoute']='http://pandorasaga.com/support/support6_1.html'
        self.assertEqual(official_route(homepage['officialRoute']),homepage['officialRoute'])
        self.assertEqual(section_of(homepage['officialRoute']),'home')
        self.assertEqual(official_route(homepage['officialRoute']+'?token=private'),'')
        chosen=self.chosen_entry([sitemap,homepage])
        self.assertEqual(chosen['id'],homepage['id']);self.assertEqual(chosen['entry'],'главная страница')
        homepage['limited']=True
        self.assertEqual(self.chosen_entry([sitemap,homepage])['id'],sitemap['id'])
        homepage['limited']=False;homepage['status']='no-compatible-edition'
        self.assertEqual(self.chosen_entry([sitemap,homepage])['id'],sitemap['id'])

    def test_latest_usable_official_home_precedes_fewer_placeholders(self):
        scope='pandorasaga.com/'
        old=self.site_row('https://pandorasaga.com/index.action',scope)
        old.update(officialRoute='https://pandorasaga.com/index.action',capture='20101127142237')
        latest=self.site_row('http://pandorasaga.com/index.action',scope,placeholders=51)
        latest.update(officialRoute='http://pandorasaga.com/index.action',capture='20200220004206')
        for rows in ([old,latest],[latest,old]):
            with self.subTest(order=[row['id'] for row in rows]):
                chosen=self.chosen_entry(rows)
                self.assertEqual(chosen['id'],latest['id'])
                self.assertEqual(chosen['entry'],'главная страница')
        latest['limited']=True
        self.assertEqual(self.chosen_entry([old,latest])['id'],old['id'])
        latest['limited']=False;latest['status']='no-compatible-edition'
        self.assertEqual(self.chosen_entry([old,latest])['id'],old['id'])

    def test_nonofficial_home_keeps_existing_placeholder_preference(self):
        scope='example.blog.jp/'
        old=self.site_row('https://example.blog.jp/',scope)
        old['capture']='20101127142237'
        latest=self.site_row('http://example.blog.jp/',scope,placeholders=12)
        latest['capture']='20200220004206'
        self.assertEqual(self.chosen_entry([old,latest])['id'],old['id'])

    def test_late_public_routes_and_sections(self):
        for suffix,section in (
                ('/game_data/game_data_2_04.html','gamedata'),
                ('/game_data/game_data_1_01_06_01.html','gamedata'),
                ('/sp/event/index.html','events'),
                ('/sp/equipment/index.html','gamedata'),
                ('/sp/effect/index.html','gamedata'),
                ('/sp/equipment_wiki/index.html','gamedata'),
                ('/lp_2013_08/race.html','gamedata')):
            with self.subTest(suffix=suffix):
                url='http://pandorasaga.com'+suffix
                self.assertEqual(official_route(url),url)
                self.assertEqual(section_of(url),section)
                self.assertEqual(official_route(url+'?token=private'),'')
                self.assertEqual(official_route(url,limited=True),'')
                d,a=self.fixture()
                d['version']=2
                d['pages'][0].update(scope='pandorasaga.com/',officialRoute=url)
                out={}
                build_catalog(d,a,out.__setitem__,lambda t,b:b,escape)
                self.assertIn('data-section="'+section+'"',out['archive-catalog.html'])
                self.assertIn(url,out['archive-catalog.html'])
        for suffix in ('/game_data/../private.html','/sp/account/index.html','/sp/event/secret.html','/lp_2013_08/login.html'):
            self.assertEqual(official_route('https://pandorasaga.com'+suffix),'')
