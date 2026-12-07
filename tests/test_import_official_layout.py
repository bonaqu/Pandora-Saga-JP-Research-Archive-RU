"""Synthetic regression for the explicitly reviewed official CSS version binding."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import clean_wayback_html as cleaner
from bs4 import BeautifulSoup
from import_common import digest,key


class OfficialLayoutBindingTests(unittest.TestCase):
    def fixture(self):
        url='http://pandorasaga.com/community/synthetic.html'
        raw=b'''<!doctype html><html><head><title>Synthetic source</title>
        <link rel="stylesheet" href="/img/main.css"></head><body>
        <div class="all_bottom"><div class="all_shadow"><div class="main_body_base">
        <div class="sub_mainbox"><table><tr><td>Keep this body</td></tr></table>
        <form action="/login"><input value="Inert" onclick="bad()"></form>
        <script>bad()</script></div></div></div></div></body></html>'''
        page={'status':'downloaded','requested':url,'actual':url,'timestamp':'20101127200544',
              'format':'html','sha256':digest(raw),'clean':'pages/'+key(url)+'.html','raw':'raw/'+key(url)+'.bin'}
        records={url:page};payloads={url:raw};pins={}
        for css_url,(actual,capture,_) in cleaner.OFFICIAL_LAYOUT_CSS.items():
            name=css_url.rsplit('/',1)[1]
            text=b'@import "top.css"; @import "sub.css";' if name=='main.css' else (
                b'.all_shadow{background:#eee}.main_right{width:690px}' if css_url.startswith('https:') else
                b'.body_shadow{background:#f80}.main_right{width:690px}')
            pins[css_url]=(actual,capture,digest(text));payloads[css_url]=text
            records[css_url]={'status':'downloaded','requested':css_url,'actual':actual,'timestamp':capture,
                'format':'css','mime':'text/css','sha256':digest(text),'bytes':len(text),
                'clean':'assets/'+key(css_url)+'.css','raw':'raw/'+key(css_url)+'.bin'}
        return raw,page,records,payloads,pins

    def test_exact_reviewed_chain_changes_only_stylesheet_binding_and_records_provenance(self):
        raw,page,records,payloads,pins=self.fixture();bindings=[]
        with patch.object(cleaner,'OFFICIAL_2010_HTML',{}):
            before,_=cleaner.clean_html(raw,page,records,set())
        with patch.object(cleaner,'OFFICIAL_2010_HTML',{digest(raw):page['timestamp']}),patch.object(cleaner,'OFFICIAL_LAYOUT_CSS',pins):
            after,_=cleaner.clean_html(raw,page,records,set(),stylesheet_bindings=bindings)
            old=BeautifulSoup(before,'html.parser');new=BeautifulSoup(after,'html.parser')
            self.assertEqual(new.link['href'],'../assets/'+key(cleaner.OFFICIAL_MAIN_2010)+'.css')
            self.assertEqual(len(bindings),1);self.assertEqual(bindings[0]['pageSha256'],digest(raw))
            self.assertEqual(bindings[0]['originalUrl'],cleaner.OFFICIAL_MAIN_HTTP)
            self.assertEqual(len(bindings[0]['dependencyCaptures']),2)
            new.link['href']=old.link['href'];self.assertEqual(str(new),str(old),'body, node order and all other attributes stay unchanged')
            self.assertIsNone(new.script);self.assertIsNone(new.form);self.assertTrue(new.input.has_attr('disabled'))
            with tempfile.TemporaryDirectory() as td:
                root=Path(td);(root/'raw').mkdir()
                for url,record in records.items():(root/record['raw']).write_bytes(payloads[url])
                (root/'manifest.json').write_text(json.dumps({'version':1,'scope':'pandorasaga.com/','records':records}))
                clean=cleaner.clean_site(root);manifest=json.loads((clean/'clean-manifest.json').read_text())
                row=next(r for r in manifest['files'] if r['url']==page['requested'])
                self.assertEqual(row['reviewedStylesheetBindings'],bindings)
                main=(clean/records[cleaner.OFFICIAL_MAIN_2010]['clean']).read_text()
                self.assertIn(key('https://pandorasaga.com/img/top.css')+'.css',main)
                self.assertIn(key('https://pandorasaga.com/img/sub.css')+'.css',main)
                for url,record in records.items():self.assertEqual((root/record['raw']).read_bytes(),payloads[url])

    def test_unreviewed_or_different_page_context_keeps_normal_binding(self):
        raw,page,records,_,pins=self.fixture()
        cases=[('unreviewed',raw,{}),('date',raw,{'timestamp':'20130507120000'}),
            ('foreign-host',raw,{'actual':'http://other.example/community/synthetic.html'}),
            ('credentials',raw,{'actual':'http://user@pandorasaga.com/community/synthetic.html'}),
            ('port',raw,{'actual':'http://pandorasaga.com:81/community/synthetic.html'}),
            ('new-layout',raw.replace(b'class="all_shadow"',b'class="all_shadow body_shadow"'),{}),
            ('old-2008-layout',raw.replace(b'class="sub_mainbox"',b'class="main_area"'),{}),
            ('duplicate-wrapper',raw.replace(b'</body>',b'<div class="all_shadow"></div></body>'),{}),
            ('duplicate-link',raw.replace(b'</head>',b'<link rel="stylesheet" href="/img/main.css"></head>'),{})]
        for name,value,changes in cases:
            with self.subTest(name=name):
                rec={**page,**changes,'sha256':digest(value)}
                approved={} if name=='unreviewed' else {digest(value):page['timestamp']}
                with patch.object(cleaner,'OFFICIAL_2010_HTML',approved),patch.object(cleaner,'OFFICIAL_LAYOUT_CSS',pins):
                    bindings=[];cleaner.clean_html(value,rec,records,set(),stylesheet_bindings=bindings)
                    self.assertEqual(bindings,[])
        with patch.object(cleaner,'OFFICIAL_2010_HTML',{digest(raw):page['timestamp']}),patch.object(cleaner,'OFFICIAL_LAYOUT_CSS',pins):
            bindings=[];cleaner.clean_html(raw+b' ',page,records,set(),stylesheet_bindings=bindings)
            self.assertEqual(bindings,[],'metadata SHA alone cannot authorize modified source bytes')

    def test_incomplete_or_unpinned_css_chain_is_not_substituted(self):
        raw,page,records,_,pins=self.fixture();target='https://pandorasaga.com/img/top.css'
        cases=[None,{'actual':'https://pandorasaga.com/img/top.css'}, {'timestamp':'20200101000000'},
            {'sha256':'0'*64},{'clean':'assets/unrelated.css'},{'status':'failed'},
            {'format':'image'},{'requested':'http://other.example/top.css'},{'parseError':'invalid'}]
        with patch.object(cleaner,'OFFICIAL_2010_HTML',{digest(raw):page['timestamp']}),patch.object(cleaner,'OFFICIAL_LAYOUT_CSS',pins):
            for change in cases:
                with self.subTest(change=change):
                    candidate=copy.deepcopy(records)
                    if change is None:del candidate[target]
                    else:candidate[target].update(change)
                    bindings=[];text,_=cleaner.clean_html(raw,page,candidate,set(),stylesheet_bindings=bindings)
                    self.assertEqual(bindings,[])
                    self.assertEqual(BeautifulSoup(text,'html.parser').link['href'],'../assets/'+key(cleaner.OFFICIAL_MAIN_HTTP)+'.css')

    def test_latest_unused_http_captures_do_not_disable_the_exact_2010_target_chain(self):
        raw,page,records,_,pins=self.fixture()
        for url in list(records):
            if url.startswith('http:') and records[url].get('format')=='css':
                records[url].update(actual=url.replace('http:','https:'),timestamp='20191004200127',sha256='9'*64)
        with patch.object(cleaner,'OFFICIAL_2010_HTML',{digest(raw):page['timestamp']}),patch.object(cleaner,'OFFICIAL_LAYOUT_CSS',pins):
            bindings=[];text,_=cleaner.clean_html(raw,page,records,set(),stylesheet_bindings=bindings)
        self.assertEqual(len(bindings),1)
        self.assertEqual(BeautifulSoup(text,'html.parser').link['href'],'../assets/'+key(cleaner.OFFICIAL_MAIN_2010)+'.css')
        self.assertTrue(all(row['url'].startswith('https:') for row in bindings[0]['dependencyCaptures']))

    def test_other_urls_and_other_resource_kinds_keep_existing_resolution(self):
        raw,page,records,_,pins=self.fixture()
        changed=raw.replace(b'</head>',b'<link rel="icon" href="/img/main.css"></head>').replace(
            b'</body>',b'<img src="/img/main.css"><a href="/img/main.css">Inert CSS link</a></body>')
        rec={**page,'sha256':digest(changed)}
        with patch.object(cleaner,'OFFICIAL_2010_HTML',{digest(changed):page['timestamp']}),patch.object(cleaner,'OFFICIAL_LAYOUT_CSS',pins):
            bindings=[];text,_=cleaner.clean_html(changed,rec,records,set(),stylesheet_bindings=bindings)
        doc=BeautifulSoup(text,'html.parser');self.assertEqual(len(bindings),1)
        self.assertEqual(doc.find('link',rel='icon')['href'],'../assets/'+key(cleaner.OFFICIAL_MAIN_HTTP)+'.css')
        self.assertEqual(doc.img['src'],'../assets/'+key(cleaner.OFFICIAL_MAIN_HTTP)+'.css')
        self.assertFalse(doc.a.has_attr('href'))


if __name__=='__main__':unittest.main()
