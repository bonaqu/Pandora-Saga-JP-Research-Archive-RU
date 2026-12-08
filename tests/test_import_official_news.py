import copy,json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from import_common import official_news_route
from archive_catalog import official_route,section_of
import cloud_wayback as cloud

ROOT=Path(__file__).resolve().parents[1]
PREFIX='http://pandorasaga.com/top/'
class OfficialNewsTests(unittest.TestCase):
    def test_exact_public_filters_only(self):
        for suffix in ('information_past.action','information_past.action?page=10','information_past.action?code=NEWS,EVENT,UPDATE,CAMPAIGN,MAINTENANCE','information_past.action?code=BACKYARD&page=2','information_past.action?page=2&code=NEWS'):
            with self.subTest(suffix=suffix):
                url=PREFIX+suffix
                self.assertEqual(official_news_route(url),'list');self.assertFalse(cloud.skip(url))
                self.assertEqual(official_route(url),url);self.assertEqual(section_of(url),'top')
                self.assertEqual(official_route(url,limited=True),'')
        url=PREFIX+'information_detail.action?id=11145'
        self.assertEqual(official_news_route(url),'detail');self.assertFalse(cloud.skip(url))
        for suffix in ('information_past.action?code=SECRET','information_past.action?code=NEWS&token=x','information_past.action?code=NEWS,NEWS','information_past.action?code=NEWS&page=0','information_past.action?page=1&page=2','information_past.action?code=NEWS%2CEVENT','information_past.action?code=NEWS#x','information_past.action?foo=abc','information_detail.action?id=1&code=NEWS','information_detail.action?id=0','information_detail.action?id=1&id=2','information_past.action?code=NEWS&','information_past.action?&&','information_past.action?code=NEWS&&page=2','information_past.action?code=NEWS=EVENT'):
            with self.subTest(suffix=suffix):
                url=PREFIX+suffix
                self.assertEqual(official_news_route(url),'')
                self.assertTrue(cloud.skip(url))
                self.assertEqual(official_route(url),'')
        self.assertTrue(cloud.skip('https://example.com/top/information_past.action?code=NEWS'))
        self.assertTrue(cloud.skip('https://pandorasaga.com/account?code=NEWS'))
        self.assertEqual(official_news_route('https://pandorasaga.com.evil.example/top/information_past.action?code=NEWS'),'')
        start='http://pandorasaga.com/start_guide/start_guide_2_01.html'
        self.assertEqual(official_route(start),start);self.assertEqual(section_of(start),'beginner')
    def test_verified_inventory_and_preservation(self):
        doc=cloud.official_news_link_document();rows=cloud.reviewed_official_news_links(doc)
        self.assertEqual(len(rows),286);self.assertEqual(sum(r['newsKind']=='list' for r in rows),11)
        state=cloud.fresh_state()
        existing=rows[0];url=existing['url']
        self.assertTrue(cloud.queue_add(state,url,existing['stamp'],'page',cloud.OFFICIAL_SCOPE,'fixture',20))
        ident=cloud.key(cloud.OFFICIAL_SCOPE+'|'+url);state['queue'][ident].update(status='retry',attempts=4,retryAfter=123456)
        before=copy.deepcopy(state['queue'][ident])
        self.assertEqual(cloud.seed_official_news_links(state,doc),285)
        self.assertEqual(state['queue'][ident],before)
        self.assertEqual(cloud.seed_official_news_links(state,doc),0)
        self.assertTrue(all(q['scope']==cloud.OFFICIAL_SCOPE for q in state['queue'].values()))
        self.assertTrue(all(q['status']=='pending' for i,q in state['queue'].items() if i!=ident))
        for variant in ('wrong-url','bad-hash','duplicate','wrong-count'):
            bad=copy.deepcopy(doc)
            if variant=='wrong-url':bad['groups'][0]['targets'][0]['url']=PREFIX+'information_past.action?code=SECRET'
            if variant=='bad-hash':bad['groups'][0]['source']['rawSha256']='invalid'
            if variant=='duplicate':bad['groups'][0]['targets'].append(bad['groups'][0]['targets'][0])
            if variant=='wrong-count':bad['missingExactUrls']-=1
            with self.subTest(variant=variant),self.assertRaises(ValueError):cloud.reviewed_official_news_links(bad)

if __name__=='__main__':unittest.main()
