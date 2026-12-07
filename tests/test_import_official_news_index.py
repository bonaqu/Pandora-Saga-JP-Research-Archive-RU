import copy,json,sys,unittest
from pathlib import Path
from html import escape
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from official_news_index import news_rows,render_news_index
ROOT=Path(__file__).resolve().parents[1]
class NewsIndexTests(unittest.TestCase):
    def load(self):
        return [json.loads((ROOT/'data'/name).read_text(encoding='utf-8')) for name in ('archive-catalog.json','official-news-public-index.json')]
    def test_real_catalog(self):
        catalog,doc=self.load()
        rows=news_rows(catalog,doc)
        if catalog['reviewSha256'] in doc['verifiedReviewSha256s']:
            self.assertEqual(len(rows),88)
            self.assertEqual(sum(len(r['editions']) for r in rows),90)
            self.assertEqual((min(r['date'] for r in rows),max(r['date'] for r in rows)),('2008-02-08','2018-10-11'))
        out={}
        render_news_index(catalog,doc,out.__setitem__,lambda t,b:b,escape)
        for file in ('archive-news.html','archive-news-oldest.html'):
            self.assertEqual(out[file].count('data-news-id='),len(rows))
            for row in rows:
                for edition in row['editions']:
                    self.assertIn('private-review.html#page='+edition['id'],out[file])
        if catalog['reviewSha256'] in doc['verifiedReviewSha256s']:
            self.assertLess(out['archive-news.html'].index('data-news-id="11145"'),out['archive-news.html'].index('data-news-id="113"'))
            self.assertGreater(out['archive-news-oldest.html'].index('data-news-id="11145"'),out['archive-news-oldest.html'].index('data-news-id="113"'))
    def test_unverified_release_does_not_inherit_dates_or_titles(self):
        catalog,doc=self.load();catalog['reviewSha256']='f'*64
        rows=news_rows(catalog,doc)
        self.assertTrue(rows);self.assertTrue(all(not r['date'] and r['title']=='Новость №'+r['newsId'] for r in rows))
    def test_invalid_or_stale_metadata(self):
        catalog,doc=self.load()
        for change in ('date','id','source','count','duplicate'):
            bad=copy.deepcopy(doc)
            if change=='date':bad['articles'][0]['date']='2018-02-30'
            if change=='id':bad['articles'][0]['editions'][0]['url']='https://pandorasaga.com/top/information_detail.action?id=0'
            if change=='source':bad['sourceEvidenceSha256']='bad'
            if change=='count':bad['sourceEditionsVerified']-=1
            if change=='duplicate':bad['articles'].append(bad['articles'][0])
            with self.subTest(change=change),self.assertRaises(ValueError):news_rows(catalog,bad)
        if catalog['reviewSha256'] in doc['verifiedReviewSha256s']:
            bad=copy.deepcopy(catalog)
            bad['pages']=[p for p in bad['pages'] if p['id']!=doc['articles'][0]['editions'][0]['id']]
            with self.assertRaisesRegex(ValueError,'bound catalog'):news_rows(bad,doc)
    def test_title_escaping(self):
        catalog,doc=self.load()
        if catalog['reviewSha256'] not in doc['verifiedReviewSha256s']:return
        doc['articles'][0]['title']='<script>alert(1)</script>'
        out={};render_news_index(catalog,doc,out.__setitem__,lambda t,b:b,escape)
        self.assertIn('&lt;script&gt;',out['archive-news.html'])
        self.assertNotIn('<script>',out['archive-news.html'])
if __name__=='__main__':unittest.main()
