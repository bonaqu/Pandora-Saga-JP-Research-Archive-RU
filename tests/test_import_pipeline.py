import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from import_common import *
from clean_wayback_html import clean_html,clean_css,clean_site
from import_wayback import recover
import zipfile
from dom_translation import packet,apply,structure
from fetch_wayback_site import ArchiveRedirect, run
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import Request
from bs4 import BeautifulSoup

class ImportTests(unittest.TestCase):
    def test_replay_query_and_scope(self):
        stamp,u=snapshot_parts('https://web.archive.org/web/20130507123015id_/http://pandorasaga.com/top/information_detail.action?id=6729')
        self.assertEqual(stamp,'20130507123015');self.assertTrue(u.endswith('id=6729'))
        self.assertNotEqual(key(u),key(u[:-1]+'8'))
        self.assertFalse(same_scope('https://wikiwiki.jp/other/x','https://wikiwiki.jp/pandoras/'))
        self.assertEqual(original('/web/20101128000000im_/http://pandorasaga.com/x.gif','http://pandorasaga.com/a'),'http://pandorasaga.com/x.gif')
        self.assertIsNone(original('javascript:alert(1)','http://pandorasaga.com/a'))
    def test_encodings(self):
        for enc in ('cp932','euc_jp'):
            s='<html><meta charset="'+enc+'"><body>戦士と魔法</body></html>'
            self.assertIn('戦士と魔法',decode(s.encode(enc))[0])
    def test_extended_japanese_encoding(self):
        text='<meta charset="EUC-JP"><p>日本語㊥</p>'
        raw=text.encode('euc_jis_2004')
        self.assertEqual(decode(raw)[0],text)
        self.assertEqual(decode(raw)[1],'euc_jis_2004')
    def test_external_static_asset_scope(self):
        from cloud_wayback import fresh_state,queue_add
        state=fresh_state();scope='example.jp/'
        self.assertTrue(queue_add(state,'https://cdn.example.net/art.png','20101128','asset',scope,'internal:test'))
        self.assertTrue(next(iter(state['queue'].values()))['externalAsset'])
        self.assertFalse(queue_add(state,'https://cdn.example.net/other.html','20101128','page',scope,'internal:test'))
        self.assertFalse(queue_add(state,'https://cdn.example.net/other.png','20101128','asset',scope,'cdx:test'))
    def test_clean_and_dom(self):
        url='http://pandorasaga.com/a';image='http://pandorasaga.com/img/a.gif';other='http://pandorasaga.com/b';css='http://pandorasaga.com/a.css'
        rec={'actual':url,'timestamp':'20101128000000','clean':'pages/a.html','charset':'cp932'}
        records={image:{'status':'downloaded','format':'image','clean':'assets/a.gif'},other:{'status':'downloaded','format':'html','clean':'pages/b.html'},css:{'status':'downloaded','format':'css','clean':'assets/a.css'}}
        raw='''<html lang="ja"><head><meta charset="Shift_JIS"><title>戦士</title><link rel="stylesheet" href="/a.css"><script src="wombat.js"></script></head><body><div id="wm-ipp-base">Wayback</div><!-- FILE ARCHIVED ON --><table class="game"><tr><td> 攻撃 </td><td>100</td></tr></table><img src="/web/20101128000000im_/http://pandorasaga.com/img/a.gif" alt="剣"><img src="/missing.png"><a href="/b#x">次</a><a href="https://example.org/">外部</a><form action="/login"><input type="submit" value="開始" onclick="bad()"></form></body></html>'''.encode('cp932')
        text,_=clean_html(raw,rec,records,set())
        soup=BeautifulSoup(text,'html.parser')
        self.assertIsNone(soup.find(id='wm-ipp-base'));self.assertIsNone(soup.script);self.assertIsNone(soup.form)
        self.assertEqual(soup.table['class'],['game']);self.assertEqual(len(soup.select('td')),2)
        self.assertEqual(soup.img['src'],'../assets/a.gif');self.assertEqual(soup.find_all('img')[1]['src'],'../assets/missing.svg')
        self.assertEqual(soup.a['href'],'b.html#x');self.assertFalse(soup.find_all('a')[1].has_attr('href'))
        self.assertEqual(soup.link['href'],'../assets/a.css');self.assertTrue(soup.input.has_attr('disabled'))
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/'a.html';out=Path(d)/'ru.html';src.write_text(text,encoding='utf-8')
            p=packet(src);self.assertGreaterEqual(len(p['entries']),6)
            with self.assertRaises(ValueError):apply(src,p,out)
            for e in p['entries']:e['ru']='Перевод'
            apply(src,p,out)
            ru=BeautifulSoup(out.read_text(encoding='utf-8'),'html.parser')
            self.assertEqual(ru.html['lang'],'ru');self.assertEqual(structure(soup),structure(ru))
            self.assertEqual(ru.select('td')[1].text,'100')
            self.assertEqual(ru.img['alt'],'Перевод')
    def test_css_and_redirect(self):
        text=clean_css('@import "x.css"; a{background:url(img.gif)}',lambda v,k:'local/'+v)
        self.assertIn('local/x.css',text);self.assertIn('local/img.gif',text)
        with self.assertRaises(ValueError):ArchiveRedirect().redirect_request(Request('https://web.archive.org/web/2010/http://x.org'),None,302,'',{},'https://x.org')
    def test_css_preserves_bounded_signature_checked_inline_raster(self):
        import base64
        from import_common import raster_data_uri
        png='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aL5sAAAAASUVORK5CYII='
        raw=base64.b64decode(png.split(',',1)[1])
        self.assertEqual(raster_data_uri(png),('png',raw))
        self.assertEqual(clean_css('a{background:url("'+png+'")} ',lambda v,k:None),'a{background:url("'+png+'")} ')
        for value in (png.replace('image/png','image/svg+xml'),png.replace('image/png','text/html'),
                      png+'#fragment',png.replace(';base64', ';charset=utf-8;base64'),png+'\n',
                      'data:image/png;base64,'+base64.b64encode(b'<script>bad()</script>').decode(),
                      'data:image/png;base64,'+base64.b64encode(b'\x89PNG\r\n\x1a\n'+b'a'*1048576).decode(),
                      'data:image/gif;base64,R0lGODlhYQ=='.replace('YQ==','YR==')):
            self.assertIsNone(raster_data_uri(value))
        for prefix in ('@import ', '@import/* comment; {} */', '@import \n/* comment */ '):
            self.assertEqual(clean_css(prefix+'url("'+png+'");',lambda v,k:None),prefix+'url("");')
        self.assertEqual(clean_css('@import "'+png+'";',lambda v,k:None),'@import "";')
        for mime,data in [('gif',b'GIF89aTEST'),('jpeg',b'\xff\xd8\xffTEST'),('webp',b'RIFF1234WEBPTEST')]:
            value='data:image/'+mime+';base64,'+base64.b64encode(data).decode()
            self.assertEqual(raster_data_uri(value),(mime,data))
            self.assertIsNone(raster_data_uri(value.replace('image/'+mime,'image/png')))
    def test_stylesheet_rel_is_case_insensitive_in_discovery_and_cleanup(self):
        raw=b'<html><head><link rel="Stylesheet" href="/theme.css"><link rel="alternate" href="/feed.xml"></head><body>Content</body></html>'
        url='https://example.jp/article';css='https://example.jp/theme.css'
        soup=BeautifulSoup(raw,'html.parser')
        self.assertEqual(list(links(soup,url)),[(css,'asset')])
        rec={'actual':url,'timestamp':'20100101000000','clean':'pages/article.html'}
        records={css:{'status':'downloaded','format':'css','clean':'assets/theme.css'}}
        cleaned,_=clean_html(raw,rec,records,set())
        result=BeautifulSoup(cleaned,'html.parser')
        self.assertEqual(result.link['rel'],['stylesheet'])
        self.assertEqual(result.link['href'],'../assets/theme.css')
        self.assertEqual(len(result.find_all('link')),1)
    def test_image_map_discovers_pages_and_images_with_the_correct_kind(self):
        doc=BeautifulSoup('<map><area href="/guide.html#chapter"><area href="/full.jpg"><area href="javascript:bad()"></map>','html.parser')
        self.assertEqual(list(links(doc,'https://example.jp/')),
                         [('https://example.jp/guide.html','page'),('https://example.jp/full.jpg','asset')])
    def test_bounded_crawl_and_resume(self):
        class Fake:
            requests=0
            def get(self,url):
                self.requests+=1
                stamp,u=snapshot_parts(url)
                if u.endswith('/a'):
                    raw=b'<html><body><a href="/b">B</a><img src="/a.gif"><a href="http://other.jp/x">X</a></body></html>';mime='text/html'
                elif u.endswith('/b'):raw=b'<html><body>B</body></html>';mime='text/html'
                elif u.endswith('/a.gif'):raw=b'GIF89aTEST';mime='image/gif'
                else:raise AssertionError(u)
                return raw,mime,'utf-8',url,'20101128000000',u
        with tempfile.TemporaryDirectory() as d:
            args=SimpleNamespace(output=d,date='20101128',max_pages=1,max_assets=5,depth=1)
            seed='https://web.archive.org/web/20101128000000/http://test.jp/a'
            with patch('fetch_wayback_site.seeds',return_value=[seed]):
                first=Fake();run(args,first);self.assertEqual(first.requests,2)
                second=Fake();run(args,second);self.assertEqual(second.requests,1)
            records=json.loads(next(Path(d).glob('*/manifest.json')).read_text())['records']
            self.assertEqual(len(records),3)
            self.assertTrue(all(v['status']=='downloaded' for v in records.values()))
    def test_recovery_when_windows_directory_is_locked(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'raw_import';folder=root/'site';(folder/'raw').mkdir(parents=True)
            raw=b'<html><body>test</body></html>';(folder/'raw/a.bin').write_bytes(raw)
            rec={'status':'downloaded','actual':'http://a.jp/','timestamp':'20101128000000','format':'html','clean':'pages/a.html','raw':'raw/a.bin','sha256':digest(raw)}
            (folder/'manifest.json').write_text(json.dumps({'records':{'http://a.jp/':rec}}),encoding='utf-8')
            (folder/'clean').mkdir()
            (folder/'clean/old.txt').write_text('keep')
            with patch('clean_wayback_html.shutil.copyfile',side_effect=PermissionError('WinError 5')),patch('clean_wayback_html.time.sleep'):
                archive=Path(d)/'recovered.zip';report=recover(root,archive)
            self.assertEqual(report[0]['status'],'cleaned')
            self.assertTrue(report[0]['generation'].startswith('clean-stage-'))
            self.assertEqual((folder/'clean/old.txt').read_text(),'keep')
            with zipfile.ZipFile(archive) as z:
                self.assertIsNone(z.testzip())
                self.assertIn('raw_import/site/clean/pages/a.html',z.namelist())
                self.assertIn('raw_import/site/clean/translation-packets/a.json',z.namelist())
                self.assertEqual(z.read('raw_import/site/raw/a.bin'),raw)
    def test_legacy_xhtml_meta_preserves_head_and_nested_children(self):
        raw=b'''<html><head><meta charset="UTF-8"><meta http-equiv="content-type" content="application/xhtml+xml; charset=UTF-8" /><meta http-equiv="content-style-type" content="text/css" /><title>Archive title</title><link rel="stylesheet" href="/common/assets/theme.css"></head><body><noscript><script>bad()</script></noscript><div><p>Content</p></div></body></html>'''
        rec={'actual':'https://wikiwiki.jp/pansaga/','timestamp':'20190202172425','clean':'pages/a.html'}
        records={'https://wikiwiki.jp/common/assets/theme.css':{'status':'downloaded','format':'css','clean':'assets/theme.css'}}
        cleaned,_=clean_html(raw,rec,records,set())
        soup=BeautifulSoup(cleaned,'html.parser')
        self.assertEqual(soup.title.get_text(),'Archive title')
        self.assertEqual(soup.link['href'],'../assets/theme.css')
        self.assertEqual(soup.p.get_text(),'Content')
        self.assertIsNone(soup.script)
    def test_legacy_void_links_preserve_stylesheet_order_title_and_cleanup(self):
        raw='''<html><head><meta http-equiv="content-type" content="text/html; charset=UTF-8"/>
        <link rel="alternate" href="/rss"><link rev="made" href="mailto:test@example.jp"/>
        <link rel="stylesheet" href="/theme.css"/><link rel="stylesheet" href="/extra.css"/>
        <style>body{background:url(/image.gif)}</style><script src="/old.js"></script>
        <title>保存された見出し</title></head><body><p>本文</p>
        <form action="/send"><input type="submit" value="送信" onclick="bad()"></form></body></html>'''.encode()
        parsed=BeautifulSoup(raw,'html.parser')
        self.assertIsNotNone(parsed.find('link',rev='made').find('title'))
        rec={'actual':'http://example.jp/article','timestamp':'20100101000000','clean':'pages/a.html'}
        records={
            'http://example.jp/theme.css':{'status':'downloaded','format':'css','clean':'assets/theme.css'},
            'http://example.jp/extra.css':{'status':'downloaded','format':'css','clean':'assets/extra.css'},
            'http://example.jp/image.gif':{'status':'downloaded','format':'image','clean':'assets/image.gif'},
        }
        cleaned,_=clean_html(raw,rec,records,set())
        soup=BeautifulSoup(cleaned,'html.parser')
        self.assertEqual([t['href'] for t in soup.find_all('link')],['../assets/theme.css','../assets/extra.css'])
        self.assertTrue(all(not t.contents for t in soup.find_all('link')))
        self.assertEqual(soup.title.parent,soup.head)
        self.assertEqual(soup.title.get_text(),'保存された見出し')
        self.assertEqual(soup.style.get_text(),'body{background:url("../assets/image.gif")}')
        self.assertEqual(soup.p.get_text(),'本文')
        self.assertIsNone(soup.script);self.assertIsNone(soup.form)
        self.assertTrue(soup.input.has_attr('disabled'));self.assertFalse(soup.input.has_attr('onclick'))
        self.assertFalse(soup.find('link',rev='made'))
    def test_nested_link_children_stay_inside_removed_archive_or_active_blocks(self):
        raw=b'''<html><head><link rel="alternate" href="/rss"><link rel="canonical" href="/page"/>
        <style>body{color:green}</style><title>Kept title</title><script>bad()</script></head><body>
        <div id="wm-ipp-base"><link rel="alternate" href="/archive-feed"/><style>.archive{color:red}</style></div>
        <noscript><link rel="alternate" href="/noscript-feed"/><style>.noscript{color:red}</style></noscript>
        <iframe src="https://remote.example/"></iframe><p>Kept body</p></body></html>'''
        rec={'actual':'http://example.jp/article','timestamp':'20100101000000','clean':'pages/a.html'}
        cleaned,_=clean_html(raw,rec,{},set())
        soup=BeautifulSoup(cleaned,'html.parser')
        self.assertEqual(soup.title.get_text(),'Kept title')
        self.assertEqual([t.get_text() for t in soup.find_all('style')],['body{color:green}'])
        self.assertEqual(soup.p.get_text(),'Kept body')
        self.assertIsNone(soup.find(id='wm-ipp-base'))
        for tag in ('link','script','noscript','iframe'):
            self.assertIsNone(soup.find(tag))
        self.assertIsNotNone(soup.find('span',class_='archive-inactive'))
    def test_wiki_static_platform_scope(self):
        seed='https://wikiwiki.jp/pansaga/'
        self.assertTrue(permitted_resource('https://wikiwiki.jp/common/assets/dist/css/skin.css',seed,'asset'))
        self.assertFalse(permitted_resource('https://wikiwiki.jp/common/assets/dist/css/skin.css',seed,'page'))
        self.assertFalse(permitted_resource('https://wikiwiki.jp/other/',seed,'page'))
        self.assertFalse(permitted_resource('https://other.example/common/assets/skin.css',seed,'asset'))
    def test_manifest_inert_and_safe_path(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'raw').mkdir();raw=b'<html><head></head><body><table><tr><td>1</td></tr></table></body></html>'
            (root/'raw/a.bin').write_bytes(raw)
            m={'records':{'http://a.jp/':{'status':'downloaded','actual':'http://a.jp/','timestamp':'20101128000000','format':'html','clean':'pages/a.html','raw':'raw/a.bin','sha256':digest(raw)}}}
            (root/'manifest.json').write_text(json.dumps(m),encoding='utf-8')
            clean_site(root)
            self.assertTrue((root/'clean/pages/a.html').is_file())
            self.assertEqual((root/'raw/a.bin').read_bytes(),raw)
            with self.assertRaises(ValueError):safe_file(root,'../outside')
if __name__=='__main__':unittest.main()
