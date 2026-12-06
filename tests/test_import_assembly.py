import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from bs4 import BeautifulSoup
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from assemble_wayback import assemble,shared_static_assets,shared_html_pages,SHARED_STATIC
from import_common import key,digest,canonical_zip
from clean_wayback_html import rewriter,relative

class TestAssembly(unittest.TestCase):
    def make_archive(self, path, rows, scope='example.jp/'):
        records={}
        files={}
        for url,raw,fmt,stamp in rows:
            rid=key(url)
            mime={'html':'text/html','image':'image/gif','css':'text/css','font':'font/woff'}[fmt]
            clean=('pages/'+rid+'.html') if fmt=='html' else ('assets/'+rid+{'css':'.css','image':'.gif','font':'.woff'}[fmt])
            records[url]={'status':'downloaded','requested':url,'actual':url,'timestamp':stamp,
                          'mime':mime,'charset':'utf-8','format':fmt,'raw':'raw/'+rid+'.bin',
                          'clean':clean,'bytes':len(raw),'sha256':digest(raw)}
            files['raw/'+rid+'.bin']=raw
        with ZipFile(path,'w') as z:
            prefix='raw_import/example/'
            z.writestr(prefix+'manifest.json',json.dumps({'version':1,'scope':scope,'records':records}))
            for name,raw in files.items():
                z.writestr(prefix+name,raw)
            z.writestr(prefix+'clean/clean-manifest.json',json.dumps({'files':[{'url':u,'unresolvedLinks':['https://example.jp/icon.gif']} for u,r in records.items() if r['format']=='html']}))
    def test_mmofan_assembly_keeps_only_thematic_html(self):
        with TemporaryDirectory() as td:
            p=Path(td);a=p/'a.zip';out=p/'out.zip'
            good='https://mmofan.blog39.fc2.com/blog-entry-3220.html'
            bad='http://mmofan.blog39.fc2.com/blog-category-332.html'
            def page(title):
                return ('<html><title>'+title+'</title><body><aside>パンドラサーガ</aside><div id="box_main"><div class="entry_title">'+title+'</div></div></body></html>').encode()
            self.make_archive(a,[(good,page('パンドラサーガ'),'html','20100101000000'),(bad,page('別のゲーム'),'html','20100101000000')],scope='mmofan.blog39.fc2.com/')
            before=digest(a.read_bytes())
            r=assemble([a],out)
            self.assertEqual(r['formats'],{'html':1})
            self.assertEqual(r['excluded'],1)
            self.assertEqual(r['excludedMixedTopicCaptures'][0]['url'],bad)
            self.assertEqual(r['excludedMixedTopicCaptures'][0]['sha256'],digest(page('別のゲーム')))
            self.assertEqual(before,digest(a.read_bytes()))
    def test_merge_and_restore_links_keep_conflicts(self):
        with TemporaryDirectory() as td:
            p=Path(td);a=p/'a.zip';b=p/'b.zip';out=p/'out.zip'
            url='https://example.jp/guide.html'
            img='https://example.jp/icon.gif'
            html='<html><body><p>日本語</p><img src="icon.gif"><script>alert(1)</script></body></html>'.encode()
            self.make_archive(a,[(url,html,'html','20100101000000')])
            self.make_archive(b,[(url,html+b' ','html','20110101000000'),(img,b'GIF89a123','image','20100101000001')])
            hashes=[digest(x.read_bytes()) for x in (a,b)]
            r=assemble([a,b],out)
            self.assertEqual(r['formats'],{'html':1,'image':1})
            self.assertEqual(r['conflicts'][0]['timestamp'],'20110101000000')
            self.assertEqual(r['selected'][0]['timestamp'],'20100101000000')
            self.assertEqual(r['linkComparison'][0]['before'],1)
            self.assertEqual(r['linkComparison'][0]['after'],0)
            self.assertEqual(hashes,[digest(x.read_bytes()) for x in (a,b)])
            with ZipFile(out) as z:
                name=next(n for n in z.namelist() if n.endswith('/clean/pages/'+key(url)+'.html'))
                doc=BeautifulSoup(z.read(name),'html.parser')
                self.assertEqual(doc.img['src'],'../assets/'+key(img)+'.gif')
                self.assertIsNone(doc.script)
                self.assertEqual(z.read(name.split('/clean/')[0]+'/raw/'+key(url)+'.bin'),html)
            with self.assertRaises(ValueError):assemble([a,b],out)
    def test_duplicate_and_excluded_and_cross_scope(self):
        with TemporaryDirectory() as td:
            p=Path(td);a=p/'a.zip';b=p/'b.zip';c=p/'c.zip';d=p/'d.zip';out=p/'out.zip'
            url='https://example.jp/guide.html'
            html=b'<html><body><img src="/icon.gif"></body></html>'
            row=(url,html,'html','20100101000000')
            self.make_archive(a,[row]);self.make_archive(b,[row])
            self.make_archive(c,[('https://wikiwiki.jp/pandoras/',b'<html></html>','html','20100101000000')],scope='wikiwiki.jp/pandoras/')
            self.make_archive(d,[('https://example.jp/icon.gif',b'GIF89a123','image','20100101000001')],scope='example.jp/another/')
            r=assemble([a,b,c,d],out)
            self.assertEqual(r['duplicates'],1)
            self.assertEqual(r['excluded'],1)
            self.assertEqual(r['scopes'],2)
            self.assertEqual(r['linkComparison'][0]['after'],1)
    def test_canonical_zip_order_metadata_and_duplicates(self):
        from zipfile import ZipInfo
        with TemporaryDirectory() as td:
            p=Path(td);a=p/'a.zip';b=p/'b.zip';x=p/'x.zip';y=p/'y.zip'
            for path,order,year in ((a,['b','a'],2020),(b,['a','b'],2025)):
                with ZipFile(path,'w') as z:
                    for name in order:
                        info=ZipInfo(name,(year,1,1,0,0,0))
                        z.writestr(info,name.encode())
            original=[digest(v.read_bytes()) for v in (a,b)]
            canonical_zip(a,x);canonical_zip(b,y)
            self.assertEqual(x.read_bytes(),y.read_bytes())
            with ZipFile(x) as z:
                self.assertEqual(z.namelist(),['a','b'])
                self.assertEqual(z.getinfo('a').date_time,(1980,1,1,0,0,0))
                self.assertEqual(z.read('b'),b'b')
            self.assertEqual(original,[digest(v.read_bytes()) for v in (a,b)])
            with self.assertRaises(FileExistsError):canonical_zip(a,x)
            from warnings import catch_warnings,simplefilter
            bad=p/'duplicate.zip'
            with catch_warnings():
                simplefilter('ignore',UserWarning)
                with ZipFile(bad,'w') as z:
                    z.writestr('duplicate',b'a')
                    z.writestr('duplicate',b'b')
            with self.assertRaisesRegex(ValueError,'Duplicate derived ZIP member'):
                canonical_zip(bad,p/'bad-output.zip')

    def test_repeat_assembly_same_input_bytes(self):
        with TemporaryDirectory() as td:
            p=Path(td);a=p/'a.zip';x=p/'x.zip';y=p/'y.zip'
            self.make_archive(a,[('https://example.jp/guide.html','<html><body>日本語</body></html>'.encode(),'html','20100101000000')])
            before=digest(a.read_bytes())
            assemble([a],x);assemble([a],y)
            self.assertEqual(x.read_bytes(),y.read_bytes())
            self.assertEqual(before,digest(a.read_bytes()))
    def test_virtual_relative_paths_independent_of_cwd(self):
        import os
        from unittest.mock import patch
        cases=[('pages/a.html','assets/b.png','../assets/b.png'),
               ('assets/a.css','assets/b.woff','b.woff'),
               ('pages/a.html','../../other/clean/assets/b.png','../../../other/clean/assets/b.png'),
               ('assets/a.css','../../other/clean/assets/b.png','../../../other/clean/assets/b.png')]
        for cwd in ('/','/tmp','/a/b/c/d'):
            with patch.object(os,'getcwd',return_value=cwd):
                for src,dest,expected in cases:
                    self.assertEqual(relative(src,dest),expected)
    def test_reviewed_shared_platform_asset_and_provenance(self):
        import base64,posixpath
        with TemporaryDirectory() as td:
            p=Path(td);a=p/'a.zip';b=p/'b.zip';out=p/'out.zip'
            u='http://one.blog.fc2.com/guide.html'
            img=next(u for u,f in SHARED_STATIC.items() if f=='image')
            raw=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aL5sAAAAASUVORK5CYII=')
            self.make_archive(a,[(u,('<html><body><img src="'+img+'"><a href="'+img+'">link</a></body></html>').encode(),'html','20100101000000')],scope='one.blog.fc2.com/')
            self.make_archive(b,[(img,raw,'image','20100101000001')],scope='two.blog12.fc2.com/')
            # make_archive uses GIF metadata by default; the shared resource is PNG.
            with ZipFile(b) as z:members={n:z.read(n) for n in z.namelist()}
            m=json.loads(members['raw_import/example/manifest.json'])
            m['records'][img].update(mime='image/png',clean='assets/'+key(img)+'.png')
            members['raw_import/example/manifest.json']=json.dumps(m).encode()
            with ZipFile(b,'w') as z:
                for n,v in members.items():z.writestr(n,v)
            before=[digest(x.read_bytes()) for x in (a,b)]
            r=assemble([a,b],out)
            self.assertEqual(r['formats'],{'html':1,'image':1})
            self.assertEqual(len(r['sharedStaticReferences']),1)
            evidence=r['sharedStaticReferences'][0]
            self.assertEqual(evidence['sourceScope'],'two.blog12.fc2.com/')
            self.assertEqual(evidence['sha256'],digest(raw))
            self.assertEqual(evidence['timestamp'],'20100101000001')
            with ZipFile(out) as z:
                n=next(n for n in z.namelist() if n.endswith('/clean/pages/'+key(u)+'.html'))
                doc=BeautifulSoup(z.read(n),'html.parser')
                dest=posixpath.normpath(posixpath.join(posixpath.dirname(n),doc.img['src']))
                self.assertEqual(z.read(dest),raw)
                self.assertFalse(doc.a.has_attr('href'))
            self.assertEqual(before,[digest(x.read_bytes()) for x in (a,b)])
    def test_shared_static_rejects_conflict_redirect_and_foreign_scope(self):
        img=next(u for u,f in SHARED_STATIC.items() if f=='image')
        rec={'actual':img,'format':'image','status':'downloaded','clean':'assets/a.png','sha256':'a','timestamp':'20100101000000'}
        with TemporaryDirectory() as td:
            p=Path(td)
            groups={'one.blog.fc2.com/':(p/'one',{}),
                    'two.blog12.fc2.com/':(p/'two',{img:rec}),
                    'other.example.jp/':(p/'other',{})}
            shared,_=shared_static_assets(groups)
            self.assertIn(img,shared[p/'one'])
            self.assertNotIn(p/'other',shared)
            groups['three.blog.fc2.com/']=(p/'three',{img:{**rec,'sha256':'b'}})
            shared,_=shared_static_assets(groups)
            self.assertNotIn(p/'one',shared)
            groups.pop('three.blog.fc2.com/')
            groups['two.blog12.fc2.com/']=(p/'two',{img:{**rec,'actual':'https://example.jp/redirect.png'}})
            self.assertEqual(shared_static_assets(groups),({},{}))
            groups['two.blog12.fc2.com/']=(p/'two',{img:{**rec,'format':'html'}})
            self.assertEqual(shared_static_assets(groups),({},{}))

    def test_fc2_header_styles_and_logo_restore_only_exact_allowed_resources(self):
        import base64,posixpath
        with TemporaryDirectory() as td:
            p=Path(td);a=p/'a.zip';b=p/'b.zip';out=p/'out.zip'
            page='http://one.blog.fc2.com/guide.html'
            css='http://static.fc2.com/css_cn/common/headbar/120710style.css'
            logo='http://static.fc2.com/image/headbar/sh_fc2blogheadbar_logo.png'
            ad='http://static.fc2.com/css/blog/entry_adult.css'
            image=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aL5sAAAAASUVORK5CYII=')
            style=b'#sh_fc2blogheadbar { height: 24px; }'
            html=('<html><head><link rel="stylesheet" href="'+css+'"><link rel="stylesheet" href="'+ad+'"></head>'
                  '<body><div id="sh_fc2blogheadbar"><img src="'+logo+'"><img src="'+logo.replace('http:','https:')+'"></div></body></html>').encode()
            self.make_archive(a,[(page,html,'html','20140804020000')],scope='one.blog.fc2.com/')
            self.make_archive(b,[(css,style,'css','20140804021915'),(logo,image,'image','20121127050647'),
                                 (ad,b'.AdContainer { color: red; }','css','20190605220147')],scope='two.blog12.fc2.com/')
            before=[digest(v.read_bytes()) for v in (a,b)]
            report=assemble([a,b],out)
            self.assertEqual({r['url'] for r in report['sharedStaticReferences']},{css,logo})
            with ZipFile(out) as z:
                name=next(n for n in z.namelist() if n.endswith('/clean/pages/'+key(page)+'.html'))
                doc=BeautifulSoup(z.read(name),'html.parser')
                def content(path):return z.read(posixpath.normpath(posixpath.join(posixpath.dirname(name),path)))
                self.assertEqual(content(doc.find_all('link')[0]['href']),style)
                self.assertFalse(doc.find_all('link')[1].has_attr('href'))
                self.assertEqual(content(doc.find_all('img')[0]['src']),image)
                self.assertEqual(doc.find_all('img')[1]['src'],'../assets/missing.svg')
            self.assertEqual(before,[digest(v.read_bytes()) for v in (a,b)])

    def test_legacy_wiki_scope_restores_its_styles_and_nested_image(self):
        import posixpath
        with TemporaryDirectory() as td:
            p=Path(td);a=p/'a.zip';b=p/'b.zip';out=p/'out.zip'
            page='http://wiki.livedoor.jp/bandaidyu/'
            css='http://image02.wiki.livedoor.jp/css/usr/common.css'
            image='http://static.wiki.livedoor.jp/img/usr_second/common/header_status_all.gif'
            ad='http://image01.wiki.livedoor.jp/css/usr/ads.css'
            html=('<html><head><link rel="stylesheet" href="'+css+'"><link rel="stylesheet" href="'+ad+'"></head>'
                  '<body class="layout-3"><div id="main">日本語</div><img src="'+image+'"></body></html>').encode()
            style=('body.layout-3 #main { background-image: url("'+image+'"); width: 60%; }').encode()
            self.make_archive(a,[(page,html,'html','20101016061846')],scope='wiki.livedoor.jp/')
            self.make_archive(b,[(css,style,'css','20101016090543'),(image,b'GIF89a123','image','20101016090618'),
                                 (ad,b'.ad { color: red; }','css','20101016090515')],scope='wiki.livedoor.jp/bandaidyu/')
            before=[digest(v.read_bytes()) for v in (a,b)]
            report=assemble([a,b],out)
            evidence={r['url']:r for r in report['sharedStaticReferences']}
            self.assertEqual(set(evidence),{css,image})
            self.assertEqual(evidence[css]['sourceScope'],'wiki.livedoor.jp/bandaidyu/')
            self.assertEqual(evidence[css]['scope'],'wiki.livedoor.jp/')
            self.assertEqual(evidence[css]['sha256'],digest(style))
            self.assertEqual(evidence[css]['timestamp'],'20101016090543')
            with ZipFile(out) as z:
                name=next(n for n in z.namelist() if n.endswith('/clean/pages/'+key(page)+'.html'))
                doc=BeautifulSoup(z.read(name),'html.parser')
                css_path=posixpath.normpath(posixpath.join(posixpath.dirname(name),doc.find_all('link')[0]['href']))
                img_path=posixpath.normpath(posixpath.join(posixpath.dirname(name),doc.img['src']))
                self.assertIn('url("'+key(image)+'.gif")',z.read(css_path).decode())
                self.assertEqual(z.read(img_path),b'GIF89a123')
                self.assertFalse(doc.find_all('link')[1].has_attr('href'))
                self.assertEqual(doc.body['class'],['layout-3'])
                self.assertEqual(z.read(name.split('/clean/')[0]+'/raw/'+key(page)+'.bin'),html)
            self.assertEqual(before,[digest(v.read_bytes()) for v in (a,b)])

    def test_legacy_wiki_reuse_rejects_other_accounts_redirects_and_ambiguous_owners(self):
        page='http://wiki.livedoor.jp/bandaidyu/'
        css='http://image02.wiki.livedoor.jp/css/usr/common.css'
        html={'actual':page,'format':'html','status':'downloaded','clean':'pages/a.html','sha256':'a','timestamp':'20101016061846'}
        asset={'actual':css,'format':'css','status':'downloaded','clean':'assets/a.css','sha256':'b','timestamp':'20101016090543'}
        with TemporaryDirectory() as td:
            p=Path(td)
            groups={'wiki.livedoor.jp/':(p/'legacy',{page:html}),
                    'wiki.livedoor.jp/bandaidyu/':(p/'wiki',{css:asset}),
                    'wiki.livedoor.jp/other/':(p/'other',{})}
            shared,_=shared_static_assets(groups)
            self.assertIn(css,shared[p/'legacy'])
            self.assertNotIn(p/'other',shared)
            for change in ({'actual':page+'?redirected'},{'status':'failed'},{'parseError':'invalid'},{'format':'image'}):
                groups['wiki.livedoor.jp/']=(p/'legacy',{page:{**html,**change}})
                self.assertEqual(shared_static_assets(groups),({},{}))
            for other in ('http://wiki.livedoor.jp/other/','http://wiki.livedoor.jp/bandaidyu-other/','https://wiki.livedoor.jp/bandaidyu/'):
                groups['wiki.livedoor.jp/']=(p/'legacy',{other:{**html,'actual':other}})
                self.assertEqual(shared_static_assets(groups),({},{}))
            groups['wiki.livedoor.jp/']=(p/'legacy',{page:html,'http://wiki.livedoor.jp/other/':{**html,'actual':'http://wiki.livedoor.jp/other/'}})
            self.assertEqual(shared_static_assets(groups),({},{}))
            groups['wiki.livedoor.jp/']=(p/'legacy',{page:html})
            for change in ({'actual':css+'?redirected'},{'status':'failed'},{'parseError':'invalid'},{'format':'html'}):
                groups['wiki.livedoor.jp/bandaidyu/']=(p/'wiki',{css:{**asset,**change}})
                self.assertEqual(shared_static_assets(groups),({},{}))
            groups['wiki.livedoor.jp/bandaidyu/']=(p/'wiki',{css:asset})
            for checksum in ('b','conflicting'):
                groups['wiki.livedoor.jp/other/']=(p/'other',{css:{**asset,'sha256':checksum}})
                self.assertEqual(shared_static_assets(groups),({},{}))
            groups['wiki.livedoor.jp/other/']=(p/'other',{})
            groups['wiki.livedoor.jp/']=(p/'legacy',{page:html,css:{**asset,'status':'failed'}})
            self.assertEqual(shared_static_assets(groups),({},{}))

    def test_legacy_wiki_account_theme_keeps_exact_query_scheme_and_owner(self):
        import posixpath
        from copy import deepcopy
        with TemporaryDirectory() as td:
            p=Path(td);a=p/'a.zip';b=p/'b.zip';out=p/'out.zip'
            page='http://wiki.livedoor.jp/bandaidyu/'
            theme='http://image01.wiki.livedoor.jp/b/u/bandaidyu/site.css?2-3'
            variants=[theme.replace('?2-3','?2-4'),theme.replace('http:','https:'),theme.replace('/bandaidyu/','/other/')]
            urls=[theme,*variants]
            raw=('<html><head>'+''.join('<link rel="stylesheet" href="'+url+'">' for url in urls)+
                 '</head><body><div id="content">本文</div></body></html>').encode()
            style=b'#content { width: 720px; }'
            self.make_archive(a,[(page,raw,'html','20101016061846')],scope='wiki.livedoor.jp/')
            self.make_archive(b,[(url,style,'css','20220725063320') for url in urls],scope='wiki.livedoor.jp/bandaidyu/')
            hashes=[digest(path.read_bytes()) for path in (a,b)]
            report=assemble([a,b],out)
            self.assertEqual([row['url'] for row in report['sharedStaticReferences']],[theme])
            with ZipFile(out) as z:
                name=next(n for n in z.namelist() if n.endswith('/clean/pages/'+key(page)+'.html'))
                links=BeautifulSoup(z.read(name),'html.parser').find_all('link')
                target=posixpath.normpath(posixpath.join(posixpath.dirname(name),links[0]['href']))
                self.assertEqual(z.read(target),style)
                self.assertTrue(all(not link.has_attr('href') for link in links[1:]))
                self.assertEqual(z.read(name.split('/clean/')[0]+'/raw/'+key(page)+'.bin'),raw)
            self.assertEqual(hashes,[digest(path.read_bytes()) for path in (a,b)])
            html={'actual':page,'format':'html','status':'downloaded','clean':'pages/a.html'}
            asset={'actual':theme,'format':'css','status':'downloaded','clean':'assets/a.css','sha256':'a','timestamp':'20220725063320'}
            original={'wiki.livedoor.jp/':(p/'legacy',{page:html}),
                      'wiki.livedoor.jp/bandaidyu/':(p/'owner',{theme:asset})}
            for change in ({'actual':theme.replace('http:','https:')},{'status':'failed'},{'parseError':'invalid'},{'format':'html'}):
                groups=deepcopy(original);groups['wiki.livedoor.jp/bandaidyu/'][1][theme].update(change)
                self.assertEqual(shared_static_assets(groups),({},{}))
            for checksum in ('a','different'):
                groups=deepcopy(original);groups['wiki.livedoor.jp/other/']=(p/'other',{theme:{**asset,'sha256':checksum}})
                self.assertEqual(shared_static_assets(groups),({},{}))

    def test_exact_document_scope_restores_styles_and_nested_font_without_moving_html(self):
        import posixpath
        with TemporaryDirectory() as td:
            p=Path(td);a=p/'a.zip';b=p/'b.zip';out=p/'out.zip'
            page='https://stories.example.jp/works/123/episodes/456'
            legacy='stories.example.jp/works/123/'
            exact='stories.example.jp/works/123/episodes/456'
            css='https://cdn.example.jp/story.css?v=1';font='https://cdn.example.jp/font.woff?v=1'
            raw=('<html><head><link rel="stylesheet" href="'+css+'"></head><body>Source text</body></html>').encode()
            style=('@font-face{font-family:story;src:url("'+font+'")}').encode()
            self.make_archive(a,[(page,raw,'html','20220912221159')],scope=legacy)
            self.make_archive(b,[(css,style,'css','20220912155438'),(font,b'wOFF1234','font','20220912120558')],scope=exact)
            hashes=[digest(v.read_bytes()) for v in (a,b)]
            report=assemble([a,b],out)
            self.assertEqual(len(report['sharedStaticReferences']),1)
            evidence=report['sharedStaticReferences'][0]
            self.assertEqual((evidence['scope'],evidence['sourceScope'],evidence['url']),(legacy,exact,css))
            self.assertEqual(evidence['sha256'],digest(style))
            with ZipFile(out) as z:
                name=next(n for n in z.namelist() if n.endswith('/clean/pages/'+key(page)+'.html'))
                folder='stories.example.jp-works-123--'+key(legacy)[:8]
                self.assertEqual(name,'raw_import/'+folder+'/clean/pages/'+key(page)+'.html')
                doc=BeautifulSoup(z.read(name),'html.parser')
                css_path=posixpath.normpath(posixpath.join(posixpath.dirname(name),doc.link['href']))
                self.assertIn('url("'+key(font)+'.woff")',z.read(css_path).decode())
                self.assertEqual(z.read(posixpath.join(posixpath.dirname(css_path),key(font)+'.woff')),b'wOFF1234')
                self.assertEqual(z.read(name.split('/clean/')[0]+'/raw/'+key(page)+'.bin'),raw)
            self.assertEqual(hashes,[digest(v.read_bytes()) for v in (a,b)])

    def test_exact_document_scope_rejects_ambiguous_redirected_and_non_document_scopes(self):
        from copy import deepcopy
        page='https://stories.example.jp/works/123/episodes/456'
        legacy='stories.example.jp/works/123/';exact=page.split('://',1)[1]
        css='https://cdn.example.jp/story.css?v=1'
        html={'actual':page,'format':'html','status':'downloaded','clean':'pages/a.html','sha256':'a','timestamp':'20220912221159'}
        asset={'actual':css,'format':'css','status':'downloaded','clean':'assets/a.css','sha256':'b','timestamp':'20220912155438'}
        with TemporaryDirectory() as td:
            p=Path(td)
            original={legacy:(p/'legacy',{page:html}),exact:(p/'exact',{css:asset})}
            shared,_=shared_static_assets(original)
            self.assertIn(css,shared[p/'legacy'])
            changes=[]
            for change in ({'actual':page+'?redirected'},{'status':'failed'},{'parseError':'invalid'},{'format':'image'}):
                g=deepcopy(original);g[legacy]=(p/'legacy',{page:{**html,**change}});changes.append(g)
            for change in ({'actual':css+'#redirected'},{'status':'failed'},{'parseError':'invalid'},{'format':'html'},{'format':'script'},{'format':'svg-inert'}):
                g=deepcopy(original);g[exact]=(p/'exact',{css:{**asset,**change}});changes.append(g)
            for other in (page+'/',page+'?variant=1',page.replace('/works/123/','/works/124/'),page.replace('stories.example.jp','other.example.jp')):
                g=deepcopy(original);g[legacy]=(p/'legacy',{other:{**html,'actual':other}});changes.append(g)
            for url in (page,css):
                for checksum in ('a','b','different'):
                    g=deepcopy(original);g['other.example.jp/']=(p/'other',{url:{**(html if url==page else asset),'sha256':checksum}});changes.append(g)
                g=deepcopy(original);g['other.example.jp/']=(p/'other',{'https://other.example.jp/redirect':html if url==page else asset});changes.append(g)
            for other_scope in ('other.example.jp/works/123/','stories.example.jp/works/12/','stories.example.jp/works/124/'):
                g=deepcopy(original);g[other_scope]=g.pop(legacy);changes.append(g)
            for bad_path in ('../../other','%2e%2e/%2e%2e/other'):
                other='https://stories.example.jp/works/123/'+bad_path
                g={legacy:(p/'legacy',{other:{**html,'actual':other}}),other.split('://',1)[1]:(p/'exact',{css:asset})};changes.append(g)
            g=deepcopy(original);g[legacy][1][page+'2']={**html,'actual':page+'2'};changes.append(g)
            g=deepcopy(original);g[exact][1][page]=html;changes.append(g)
            g=deepcopy(original);g[legacy][1][css]={**asset,'status':'failed'};changes.append(g)
            for g in changes:
                self.assertEqual(shared_static_assets(g),({},{}))

    def test_exact_cross_site_html_links_keep_navigation_and_provenance(self):
        import posixpath
        with TemporaryDirectory() as td:
            p=Path(td);a=p/'a.zip';b=p/'b.zip';out=p/'out.zip'
            source='https://clan.example.jp/links.html';target='https://official.example.jp/guide.html'
            raw=('<html><body><a href="'+target+'#war">Guide</a><map name="menu"><area href="'+target+'#war" alt="Guide"></map>'
                 '<img src="'+target+'"><a href="http://official.example.jp/guide.html">Other scheme</a></body></html>').encode()
            dest=b'<html><body><h1 id="war">War</h1></body></html>'
            self.make_archive(a,[(source,raw,'html','20100101000000')],scope='clan.example.jp/')
            self.make_archive(b,[(target,dest,'html','20100101000001')],scope='official.example.jp/')
            before=[digest(x.read_bytes()) for x in (a,b)]
            report=assemble([a,b],out)
            self.assertEqual(len(report['sharedPageReferences']),1)
            evidence=report['sharedPageReferences'][0]
            self.assertEqual(evidence['scope'],'clan.example.jp/')
            self.assertEqual(evidence['sourceScope'],'official.example.jp/')
            self.assertEqual(evidence['referencedBy'],source)
            self.assertEqual(evidence['url'],target)
            self.assertEqual(evidence['sha256'],digest(dest))
            self.assertEqual(evidence['timestamp'],'20100101000001')
            with ZipFile(out) as z:
                name=next(n for n in z.namelist() if n.endswith('/clean/pages/'+key(source)+'.html'))
                target_name=next(n for n in z.namelist() if n.endswith('/clean/pages/'+key(target)+'.html'))
                doc=BeautifulSoup(z.read(name),'html.parser')
                href=doc.a['href'];self.assertEqual(href,doc.area['href'])
                self.assertEqual(href.rsplit('#',1)[1],'war')
                self.assertEqual(posixpath.normpath(posixpath.join(posixpath.dirname(name),href.split('#')[0])),target_name)
                self.assertFalse(doc.find_all('a')[1].has_attr('href'))
                self.assertEqual(doc.img['src'],'../assets/missing.svg')
            self.assertEqual(before,[digest(x.read_bytes()) for x in (a,b)])

    def test_shared_html_rejects_ambiguous_redirect_failed_and_owned_targets(self):
        target='https://official.example.jp/guide.html'
        rec={'actual':target,'format':'html','status':'downloaded','clean':'pages/a.html','sha256':'a','timestamp':'20100101000000'}
        with TemporaryDirectory() as td:
            p=Path(td)
            groups={'clan.example.jp/':(p/'clan',{}),'official.example.jp/':(p/'official',{target:rec})}
            shared,_=shared_html_pages(groups)
            self.assertIn(target,shared[p/'clan'])
            self.assertNotIn(p/'official',shared)
            # Even identical bytes do not select one of two different owners.
            groups['mirror.example.jp/']=(p/'mirror',{target:dict(rec)})
            self.assertEqual(shared_html_pages(groups),({},{}))
            groups.pop('mirror.example.jp/')
            for change in ({'actual':target+'?redirected'}, {'status':'failed'}, {'parseError':'invalid'}, {'format':'image'}):
                groups['official.example.jp/']=(p/'official',{target:{**rec,**change}})
                self.assertEqual(shared_html_pages(groups),({},{}))
            groups['official.example.jp/']=(p/'official',{target:rec})
            groups['clan.example.jp/']=(p/'clan',{target:{**rec,'status':'failed'}})
            self.assertEqual(shared_html_pages(groups),({},{}))

    def test_saved_image_links_are_local_but_other_assets_stay_inert(self):
        source={'actual':'https://example.jp/gallery.html','clean':'pages/gallery.html'}
        records={
            'https://example.jp/full.jpg':{'status':'downloaded','format':'image','clean':'assets/full.jpg'},
            'https://example.jp/script.js':{'status':'downloaded','format':'script','clean':'assets/script.js'},
            'https://example.jp/theme.css':{'status':'downloaded','format':'css','clean':'assets/theme.css'},
        }
        rewrite=rewriter(records,source,set())
        self.assertEqual(rewrite('full.jpg','link'),'../assets/full.jpg')
        self.assertIsNone(rewrite('script.js','link'))
        self.assertIsNone(rewrite('theme.css','link'))
    def test_redirect_alias_is_unambiguous(self):
        old='https://example.jp/old'
        new='https://example.jp/new'
        target='https://example.jp/actual'
        source={'actual':'https://example.jp/index','clean':'pages/index.html'}
        def rec(name):
            return {'actual':target,'status':'downloaded','format':'html','clean':'pages/'+name+'.html'}
        missing=set()
        self.assertEqual(rewriter({old:rec('old')},source,missing)(target,'link'),'old.html')
        self.assertIsNone(rewriter({old:rec('old'),new:rec('new')},source,missing)(target,'link'))
        self.assertIn(target,missing)
        self.assertEqual(rewriter({old:rec('old'),new:rec('new'),target:rec('exact')},source,set())(target,'link'),'exact.html')
    def test_reject_duplicate_members_and_corrupt_raw(self):
        with TemporaryDirectory() as td:
            p=Path(td);a=p/'a.zip';out=p/'out.zip';url='https://example.jp/guide.html'
            self.make_archive(a,[(url,b'<html></html>','html','20100101000000')])
            with ZipFile(a) as z:
                members={n:z.read(n) for n in z.namelist()}
            raw=next(n for n in members if '/raw/' in n)
            members[raw]=b'<html>tampered</html>'
            with ZipFile(a,'w') as z:
                for n,v in members.items():z.writestr(n,v)
            with self.assertRaises(ValueError):assemble([a],out)
            self.assertFalse(out.exists())

if __name__=='__main__':unittest.main()
