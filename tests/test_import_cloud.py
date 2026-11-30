import json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from cloud_wayback import *
from bs4 import BeautifulSoup
class CloudTests(unittest.TestCase):
    def test_jp_filter(self):
        for lang,text,expected in [('ja','パンドラサーガの戦争攻略を説明します。日本語の文章です。',True),('en','Pandora Saga game guide in English',False),('ko','판도라 사가 게임 가이드 안내',False),('','パンドラサーガの戦争攻略を説明します。日本語の文章です。',True),('','你好，這是一個中文遊戲網站，角色技能與攻略。',False)]:
            s=BeautifulSoup(f'<html lang="{lang}"><body>{text}</body></html>','html.parser')
            self.assertEqual(language(s)[0],expected)
    def test_index_cursor(self):
        rows,cursor=index_parse(b'20101128000000 http://example.jp/a text/html 200\n\nabcdef\n')
        self.assertEqual(rows,[('20101128000000','http://example.jp/a','text/html')]);self.assertEqual(cursor,'abcdef')
        self.assertRaises(ValueError,index_parse,b'<html>error</html>')
    def test_scope_and_queue(self):
        state=fresh_state()
        self.assertTrue(queue_add(state,'https://wikiwiki.jp/pandoras/'))
        self.assertFalse(queue_add(state,'https://wikiwiki.jp/pandoras/'))
        self.assertFalse(within('https://wikiwiki.jp/other/','wikiwiki.jp/pandoras/'))
        self.assertTrue(within('https://wikiwiki.jp/common/assets/skin.css','wikiwiki.jp/pandoras/','asset'))
        self.assertFalse(within('https://wikiwiki.jp/common/assets/skin.css','wikiwiki.jp/pandoras/','page'))
        self.assertEqual(safe_scope('https://kako.5ch.io/test/read.cgi/net/1321364782'),'kako.5ch.io/test/read.cgi/net/1321364782/')
        self.assertFalse(within('https://kako.5ch.io/test/read.cgi/net/999','kako.5ch.io/test/read.cgi/net/1321364782/'))
    def test_confirmed_captures_and_multitopic_scope(self):
        state=fresh_state();seed_mode(state,'bootstrap')
        captures=json.loads((ROOT/'data/confirmed-import-captures.json').read_text(encoding='utf-8'))['rows']
        self.assertEqual(len(captures),47)
        self.assertEqual(len({x['url'] for x in captures}),47)
        q=state['queue'][key('pandorasaga.com/|http://pandorasaga.com/top/information_detail.action?id=6729')]
        self.assertEqual(q['stamp'],'20130507123015')
        self.assertEqual(safe_scope('https://ja.wikipedia.org/wiki/Pandora'),'ja.wikipedia.org/wiki/Pandora')
        self.assertFalse(within('https://ja.wikipedia.org/wiki/Other','ja.wikipedia.org/wiki/Pandora'))
        self.assertFalse(within('https://www.kyodemo.net/sdemo/r/net/99/','www.kyodemo.net/sdemo/r/net/1269851858/'))
        self.assertEqual(safe_scope('https://news.pandorasaga.com/news/1'),'pandorasaga.com/')
        self.assertIsNone(safe_scope('https://www.youtube.com/watch?v=abc'))
    def test_authenticated_seal_and_tamper(self):
        import subprocess,zipfile
        from seal_wayback import seal,unseal,fingerprint,PIN
        self.assertEqual(fingerprint(ROOT/'data/cloud-recipient-cert.pem'),PIN)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);cert=root/'cert.pem';keyfile=root/'key.pem'
            subprocess.run(['openssl','req','-x509','-newkey','rsa:3072','-nodes','-days','1','-subj','/CN=Test only','-keyout',str(keyfile),'-out',str(cert)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
            package=root/'source.zip'
            with zipfile.ZipFile(package,'w') as z:z.writestr('page.html','パンドラサーガ')
            folder=root/'sealed';m=seal(package,cert,folder,'123',pin=fingerprint(cert),chunk=128)
            self.assertGreater(len(m['parts']),1)
            unseal(folder,cert,keyfile,root/'out.zip')
            self.assertEqual(package.read_bytes(),(root/'out.zip').read_bytes())
            part=folder/m['parts'][0]['file'];b=bytearray(part.read_bytes());b[-1]^=1;part.write_bytes(b)
            with self.assertRaises(ValueError):unseal(folder,cert,keyfile,root/'bad.zip')
            self.assertFalse((root/'bad.zip').exists())
    def test_private_guard(self):
        from retain_private_wayback import private_repo
        from unittest.mock import patch
        with patch('retain_private_wayback.run',return_value=SimpleNamespace(stdout='{"nameWithOwner":"bonaqu/test","visibility":"PUBLIC"}')):
            with self.assertRaises(ValueError):private_repo('bonaqu/test')
        self.assertTrue(skip('https://test.jp/?token=secret'))
    def test_cloud_end_to_end_and_resume(self):
        class Fake:
            requests=0
            def get(self,url):
                self.requests+=1
                _,u=snapshot_parts(url)
                text='<html lang="ja"><title>パンドラサーガ</title><body>パンドラサーガの戦争攻略を説明します。日本語の文章です。<a href="/more">戦争</a></body></html>'
                if u.endswith('/en'):text='<html lang="en"><body>English game guide</body></html>'
                return text.encode(),'text/html','utf-8',url,'20101128000000',u
            def index(self,params):
                self.requests+=1
                return [('20101128000000','https://test.jp/en','text/html')],'cursor'
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);args=SimpleNamespace(state=root/'state.json',report=root/'report.json',output=root/'raw',package=root/'package.zip',mode='custom',url='https://test.jp/',retain=False,budget=9,index_pages=1,index_limit=10)
            summary=run(args,Fake())
            self.assertEqual(summary['acceptedThisRun']['html'],2)
            self.assertEqual(summary['statusCounts']['rejected-language'],1)
            self.assertEqual(summary['cleanPages'],2)
            state=json.loads(args.state.read_text());self.assertEqual(state['index']['test.jp/']['cursor'],'cursor')
            self.assertNotIn('戦争攻略',args.state.read_text())
            self.assertTrue(args.package.is_file())
if __name__=='__main__':unittest.main()
