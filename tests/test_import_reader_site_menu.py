import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from archive_catalog import reader_site_groups

class ReaderSiteMenuTest(unittest.TestCase):
    def test_all_captured_sites_and_official_sitemap(self):
        def row(n,scope,route='',status='translated',limited=False,placeholders=0):
            return dict(id=str(n)*24,scope=scope,title='Title',status=status,officialRoute=route,limited=limited,placeholders=placeholders,capture='20100101000000')
        rows=[row(1,'pandorasaga.com/','https://pandorasaga.com/'),row(2,'pandorasaga.com/','https://pandorasaga.com/gamedata/a.html'),row(3,'forum.2ch.net/','',status='no-compatible-edition'),row(4,'ameblo.jp/psdk/',limited=True),row(5,'ameblo.jp/psdk/',placeholders=10),row(6,'pandorasaga.com/','https://pandorasaga.com/support/support6_1.html',placeholders=4),row(7,'limited.example/',limited=True)]
        groups=reader_site_groups({'pages':rows})
        self.assertEqual(len(groups),4)
        self.assertEqual(groups[0][1][0]['id'],'6'*24)
        self.assertEqual(groups[0][1][0]['entry'],'карта сайта')
        self.assertEqual(groups[0][1][0]['count'],3)
        self.assertTrue(groups[-1][1][0]['limited'])
        self.assertEqual(groups[1][1][0]['id'],'5'*24)
        self.assertEqual(groups[1][1][0]['count'],2)
        self.assertEqual(groups[2][1][0]['id'],'3'*24)
        self.assertEqual(groups[2][1][0]['translated'],0)
        self.assertEqual(groups[2][1][0]['count'],1)
