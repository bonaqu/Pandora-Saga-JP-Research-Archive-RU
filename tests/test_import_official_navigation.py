import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from bs4 import BeautifulSoup

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from import_common import digest,key
from official_navigation import official_scheme_counterpart
from clean_wayback_html import clean_html,clean_site,rewriter
from dom_translation import nodes

HOST='https://pandorasaga.com/'
URL=HOST+'gamedata/gamedata1_1.html'
OTHER=URL.replace('https:','http:')

def record(url,raw=b'<html><body>Fixture</body></html>'):
 return {'requested':url,'actual':url,'timestamp':'20101128012255','status':'downloaded','format':'html',
         'sha256':digest(raw),'bytes':len(raw),'raw':'raw/'+key(url)+'.bin','clean':'pages/'+key(url)+'.html'}

class OfficialNavigationTests(unittest.TestCase):
 def test_only_exact_opposite_scheme_is_selected(self):
  self.assertEqual(official_scheme_counterpart(URL,{OTHER:'page'}),OTHER)
  self.assertEqual(official_scheme_counterpart(OTHER,{URL:'page'}),URL)
  self.assertIsNone(official_scheme_counterpart(URL,{URL:'exact',OTHER:'other'}))
  self.assertIsNone(official_scheme_counterpart(URL,{URL:None,OTHER:'other'}),'blocked/ambiguous exact target stays blocked')
  for bad in ['https://other.invalid/gamedata/gamedata1_1.html','https://pandorasaga.com:443/gamedata/gamedata1_1.html',
              'https://user@pandorasaga.com/gamedata/gamedata1_1.html','https://pandorasaga.com.evil.invalid/gamedata/gamedata1_1.html',
              'https://pandorasaga.com/gamedata/gamedata1_1.html#top','https://pandorasaga.com/gamedata/gamedata1_1.html?page=2',
              '/gamedata/gamedata1_1.html','javascript:alert(1)']:
   self.assertIsNone(official_scheme_counterpart(bad,{OTHER:'page'}),bad)
  self.assertIsNone(official_scheme_counterpart(URL,{OTHER.replace('1_1','1_2'):'page'}))

 def test_clean_link_uses_real_retained_page_without_changing_title_text(self):
  raw=('<html><head><title>原文</title></head><body><a href="'+URL+'#races" title="種族紹介">種族</a></body></html>').encode()
  source=record('http://pandorasaga.com/index.action',raw);dest=record(OTHER)
  missing=set();bindings=[]
  clean,_=clean_html(raw,source,{source['requested']:source,OTHER:dest},missing,navigation_bindings=bindings)
  soup=BeautifulSoup(clean,'html.parser');a=soup.a
  self.assertEqual(a['href'],key(OTHER)+'.html#races')
  self.assertEqual(a['title'],'種族紹介');self.assertEqual(a.text,'種族')
  self.assertEqual(a['data-archive-navigation-fallback'],'opposite-scheme')
  self.assertEqual(a['data-archive-navigation-requested'],URL)
  self.assertEqual(a['data-archive-navigation-destination'],OTHER)
  self.assertEqual(a['data-archive-navigation-capture'],'20101128012255')
  self.assertEqual(len(bindings),1);self.assertEqual(bindings[0]['destinationUrl'],OTHER)
  self.assertNotIn(URL,missing)
  self.assertEqual([(k,a,v) for k,t,a,v in nodes(soup)],[(k,a,v) for k,t,a,v in nodes(BeautifulSoup(raw,'html.parser'))])

 def test_exact_record_wins_and_assets_never_fallback(self):
  source=record('http://pandorasaga.com/index.action')
  for records in ({OTHER:record(OTHER),URL:record(URL)},):
   bindings=[];rewrite=rewriter(records,source,set(),navigation_bindings=bindings)
   self.assertEqual(rewrite(URL,'link'),key(URL)+'.html')
   self.assertEqual(bindings,[])
  image=URL.replace('.html','.png');other_image=OTHER.replace('.html','.png')
  dest=record(other_image);dest.update(format='image',clean='assets/'+key(other_image)+'.png')
  missing=set();bindings=[];rewrite=rewriter({other_image:dest},source,missing,navigation_bindings=bindings)
  self.assertIsNone(rewrite(image,'asset'));self.assertIn(image,missing);self.assertEqual(bindings,[])

 def test_invalid_or_different_destination_is_rejected(self):
  source=record('http://pandorasaga.com/index.action')
  for field,value in [('status','failed'),('format','image'),('parseError','bad'),('clean','../escape.html'),
                      ('actual','http://pandorasaga.com/login.action'),('timestamp','bad')]:
   dest=record(OTHER);dest[field]=value
   bindings=[];rewrite=rewriter({OTHER:dest},source,set(),navigation_bindings=bindings)
   self.assertIsNone(rewrite(URL,'link'),field);self.assertEqual(bindings,[])
  dest=record(OTHER);bad_exact=record(URL);bad_exact['status']='failed'
  self.assertIsNone(rewriter({OTHER:dest,URL:bad_exact},source,set())(URL,'link'))
  self.assertIsNone(rewriter({OTHER:dest},record('https://other.invalid/'),set())(URL,'link'))

 def test_clean_manifest_records_substitution_without_new_source_records(self):
  with TemporaryDirectory() as td:
   folder=Path(td);(folder/'raw').mkdir()
   a_raw=('<html><body><a href="'+URL+'">種族</a></body></html>').encode()
   b_raw=b'<html><body>Destination</body></html>'
   a=record('http://pandorasaga.com/index.action',a_raw);b=record(OTHER,b_raw)
   records={a['requested']:a,OTHER:b}
   for r,raw in [(a,a_raw),(b,b_raw)]: (folder/r['raw']).write_bytes(raw)
   manifest={'version':1,'scope':'pandorasaga.com/','records':records}
   (folder/'manifest.json').write_text(json.dumps(manifest))
   clean=clean_site(folder)
   after=json.loads((folder/'manifest.json').read_text());self.assertEqual(after,manifest)
   rows=json.loads((clean/'clean-manifest.json').read_text())['files']
   row=next(r for r in rows if r['url']==a['requested'])
   self.assertEqual(len(row['navigationFallbacks']),1)
   self.assertEqual(row['navigationFallbacks'][0]['originalUrl'],URL)
   self.assertEqual(len(list((clean/'pages').glob('*.html'))),2)

if __name__=='__main__':unittest.main()
