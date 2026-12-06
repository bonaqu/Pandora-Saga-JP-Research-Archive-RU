import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from build_private_review import build,choose,sha,visual_refs,review_index,source_limit,edition_workload
from dom_translation import packet
from assemble_wayback import file_hash

class ReviewTests(unittest.TestCase):
    def test_direct_assembly_input_is_bound_to_zip_hash(self):
        from build_private_review import verify_assembly_input
        with TemporaryDirectory() as td:
            root=Path(td);data=b'complete source package';digest=sha(data)
            p=root/('local-'+digest+'.zip');p.write_bytes(data)
            verify_assembly_input(root,{'file':p.name,'sha256':digest})
            wrong=root/('local-'+'a'*64+'.zip');wrong.write_bytes(data)
            with self.assertRaisesRegex(ValueError,'identity mismatch'):
                verify_assembly_input(root,{'file':wrong.name,'sha256':digest})
            p.write_bytes(data+b' changed')
            with self.assertRaisesRegex(ValueError,'package mismatch'):
                verify_assembly_input(root,{'file':p.name,'sha256':digest})
            for name in ('local-source.zip','../'+p.name,'local-'+digest.upper()+'.zip'):
                with self.assertRaisesRegex(ValueError,'Unrecognized'):
                    verify_assembly_input(root,{'file':name,'sha256':digest})

    def test_review_index_scope_and_status(self):
        def row(scope,title,status,images,missing):
            return {'scope':scope,'title':title,'status':status,'url':'https://example.jp/?x=1&y=2','path':'raw_import/example/clean/pages/a.html','visual':{'imageElements':images,'placeholderImages':missing}}
        s=review_index([row('a.example/','<script>','no-compatible-edition',3,2),row('pandorasaga.com/','Русская страница','translated',5,1)])
        self.assertIn('<details open><summary>pandorasaga.com/ — 1 / 1',s)
        self.assertIn('a.example/ — 0 / 1',s)
        self.assertIn('&lt;script&gt;',s)
        self.assertNotIn('<script>',s)
        self.assertIn('Изображения без явной заглушки: 1 / 3',s)
        self.assertIn('Русских редакций: 1 / 2',s)
        self.assertIn('Японский исходник',s)
    def test_fragment_audit_preserves_missing_targets(self):
        from build_private_review import fragment_info,audit_fragments
        one='raw_import/example/clean/pages/a.html';two='raw_import/example/clean/pages/b.html'
        data=b'<div id="local"></div><a href="#local">yes</a><a href="b.html#old">old</a><a href="#missing">missing</a><a href="#TOP">top</a><a href="#:~:text=foo">text directive</a><a href="b.html#%E3%81%82">unicode</a><area href="b.html#old"><a href="../assets/full.jpg#preview">Image</a>'
        info={one:fragment_info(data,one),two:fragment_info('<a name="old"></a><p id="あ"></p>'.encode(),two)}
        result,missing=audit_fragments(info)
        self.assertEqual(result,{'fragmentLinks':7,'resolvedFragments':5,'missingFragments':1,'textFragmentDirectives':1,'pagesWithMissingFragments':1})
        self.assertEqual(missing,{one:[{'target':one,'fragment':'missing'}]})
        with self.assertRaises(ValueError):fragment_info(b'<a href="https://example.jp/#x">external</a>',one)
    def test_legacy_hash_named_anchor(self):
        from build_private_review import fragment_info,audit_fragments
        p='raw_import/example/clean/pages/a.html'
        data=b'<a name="#s301"></a><a href="#s301">yes</a><a name="#ambiguous"></a><a name="#ambiguous"></a><a href="#ambiguous">no</a>'
        result,missing=audit_fragments({p:fragment_info(data,p)})
        self.assertEqual(result['resolvedFragments'],1)
        self.assertEqual(missing[p],[{'target':p,'fragment':'ambiguous'}])
        record={'requested':'https://pandorasaga.com/mypage/mileage_item_list.action','sha256':'01fd406da3cd37cf43d2e64155e77482dbe01faec53184bc7cdffccc4b1698a4'}
        self.assertEqual(source_limit(record),'login-required-snapshot')
        self.assertIsNone(source_limit({**record,'sha256':'different'}))
        item_box={**record,'requested':'https://pandorasaga.com/mypage/itembox_list.action'}
        self.assertEqual(source_limit(item_box),'login-required-snapshot')
        self.assertIsNone(source_limit({**item_box,'sha256':'different'}))
        self.assertIsNone(source_limit({**record,'requested':'https://pandorasaga.com/another-page.html'}))
    def test_pending_workload_and_capture_evidence(self):
        record={'requested':'http://kamome.2ch.net/test/read.cgi/net/1311407571/','sha256':'963fe99be61cb37faa4a09e7e4cb92277ea858879850937a15e7ac13f21a728e'}
        self.assertEqual(source_limit(record),'first-post-only-archive-gate')
        self.assertIsNone(source_limit({**record,'sha256':'different'}))
        self.assertIsNone(source_limit({**record,'requested':'https://example.jp/'}))
        def row(name,n,status,**extra):
            return {'scope':'example.jp/','title':name,'url':'https://example.jp/'+name,'path':'raw_import/example/clean/pages/'+name+'.html','status':status,'sourceNodes':n,'capture':'20111122203815','visual':{'imageElements':0,'placeholderImages':0},**extra}
        rows=[row('finished',10,'translated'),row('large',90,'no-compatible-edition'),row('small',5,'no-compatible-edition'),row('limited',1,'no-compatible-edition',sourceLimit=source_limit(record))]
        self.assertEqual(edition_workload(rows),{'sourceNodes':106,'untranslatedNodes':96,'untranslatedHtml':3,'limitedUntranslatedHtml':1,'limitedUntranslatedNodes':1,'limitedTranslatedHtml':0,'limitedTranslatedNodes':0})
        from bs4 import BeautifulSoup
        doc=BeautifulSoup(review_index(rows),'html.parser')
        self.assertEqual([x.get_text() for x in doc.select('#pending li a')],['small','large','limited'])
        self.assertIn('20111122203815',doc.select_one('#pending').get_text())
        self.assertIn('только первое сообщение',doc.select_one('#pending').get_text())
        self.assertNotIn('finished',doc.select_one('#pending').get_text())
        gated={'requested':'http://eritto.blog25.fc2.com/','sha256':'aaeae179d7836c7d319d40ad5f770d0935019cafd64e215cd0d79c5d0fab2df3'}
        self.assertEqual(source_limit(gated),'password-gated-entry')
        self.assertIsNone(source_limit({**gated,'sha256':'other'}))
        comment={'requested':'http://tsukivoice.blog66.fc2.com/blog-entry-204.html','sha256':'5be5ec98e164819fec2db669b40849e976c69faaff60fce8c656c45879a6b6b3'}
        self.assertEqual(source_limit(comment),'administrator-only-comment')
        self.assertIsNone(source_limit({**comment,'sha256':'other'}))
        translated=[row('archive-gate',41,'translated',sourceLimit=source_limit(record)),row('password-gate',216,'translated',sourceLimit=source_limit(gated))]
        self.assertEqual(edition_workload(translated),{'sourceNodes':257,'untranslatedNodes':0,'untranslatedHtml':0,'limitedUntranslatedHtml':0,'limitedUntranslatedNodes':0,'limitedTranslatedHtml':2,'limitedTranslatedNodes':257})
        index=BeautifulSoup(review_index(translated),'html.parser')
        self.assertEqual(index.get_text().count('Русская редакция доступного текста — ограниченный снимок'),2)
        self.assertIn('закрытый паролем',index.get_text())
        self.assertIn('только первое сообщение',index.get_text())
        self.assertFalse(index.select('#pending li'))
    def test_visual_refs(self):
        path='raw_import/example/clean/pages/a.html'
        data=b'<img src="../assets/missing.svg" data-archive-missing="true"><img src="../assets/real.png" srcset="../assets/real.png 2x"><link rel="stylesheet" href="../assets/main.css"><div style="background:url(\'\')"></div><a href="../assets/real.png">Full size</a><area href="next.html">'
        refs,stats=visual_refs(data,path)
        self.assertEqual(len(refs),5)
        self.assertEqual(stats,{'imageElements':2,'placeholderImages':1,'stylesheetLinks':1,'emptyCssReferences':1,'inlineRasterReferences':0})
        self.assertEqual(refs.count('raw_import/example/clean/assets/real.png'),3)
        refs,stats=visual_refs(b'@import "nested.css"; a{background:url("")}', 'raw_import/example/clean/assets/main.css',True)
        self.assertEqual(refs,['raw_import/example/clean/assets/nested.css'])
        self.assertEqual(stats['emptyCssReferences'],1)
        with self.assertRaises(ValueError):visual_refs(b'<img src="https://example.jp/a.png">',path)
        with self.assertRaises(ValueError):visual_refs(b'<a href="https://example.jp/a.png">Full size</a>',path)
        with self.assertRaises(ValueError):visual_refs(b'a{background:url(/outside.png)}',path,True)
        raster=b'data:image/gif;base64,R0lGODlhVEVTVA=='
        refs,stats=visual_refs(b'a{background:url("'+raster+b'")}',path,True)
        self.assertEqual(refs,[])
        self.assertEqual(stats['inlineRasterReferences'],1)
        self.assertEqual(stats['emptyCssReferences'],0)
        for bad in (raster.replace(b'image/gif',b'image/svg+xml'),b'data:image/gif;base64,PGh0bWw+'):
            with self.assertRaises(ValueError):visual_refs(b'a{background:url("'+bad+b'")}',path,True)
        with self.assertRaises(ValueError):visual_refs(b'<img src="'+raster+b'">',path)
    def test_conflicts_and_capture_binding(self):
        with TemporaryDirectory() as td:
            p=Path(td)/'source.html';p.write_text('<p>日本語</p>',encoding='utf-8')
            a=packet(p);a['entries'][0]['ru']='Текст'
            b=packet(p);b['entries'][0]['ru']='Другой текст'
            self.assertEqual(choose([(a,'wrong','cloud')],p,'right')[1],'no-compatible-edition')
            self.assertEqual(choose([(a,None,'legacy'),(b,'right','cloud')],p,'right')[0][0]['entries'][0]['ru'],'Другой текст')
            self.assertEqual(choose([(a,'right','a'),(b,'right','b')],p,'right')[1],'conflicting-compatible-editions')
            first=choose([(a,'right','z'),(a,'right','a')],p,'right')
            second=choose([(a,'right','a'),(a,'right','z')],p,'right')
            self.assertEqual(first,second)
            self.assertEqual(first[0][2],'a')
    def head_title_fixture(self,root):
        source=root/'source.html';before=root/'before.html'
        body='<body><p>本文</p><p>名前</p><img alt="画像" src="../assets/image.gif"></body>'
        before.write_text('<html><head></head>'+body+'</html>',encoding='utf-8')
        old=packet(before)
        for entry,text in zip(old['entries'],['Текст','Имя (名前)','Изображение']):entry['ru']=text
        old['entries'][1]['retainJapanese']=True
        title='保存された見出し'
        markup='<html><head><title>'+title+'</title></head>'+body+'</html>'
        source.write_text(markup,encoding='utf-8')
        page_id='a'*24;bound='b'*64
        evidence={'rawSha256':bound,'originalCleanSha256':old['sha256'],
                  'sourceTitleSha256':sha(title.encode()),'previousNodes':3,'title':'Сохранённый заголовок'}
        return source,before,old,markup,page_id,bound,evidence
    def test_reviewed_head_title_restores_only_title_and_preserves_every_prior_value(self):
        from bs4 import BeautifulSoup
        from dom_translation import apply,structure
        with TemporaryDirectory() as td:
            root=Path(td);source,before,old,markup,pid,bound,evidence=self.head_title_fixture(root)
            original=json.loads(json.dumps(old))
            with patch('build_private_review.REVIEWED_HEAD_TITLES',{pid:evidence}):
                match,status=choose([(old,bound,'cloud')],source,bound,page_id=pid)
            self.assertEqual(status,'translated');self.assertEqual(old,original)
            current=match[0]
            self.assertEqual(current['reviewedRecoveredHeadTitleNodes'],1)
            self.assertEqual(current['entries'][0]['ru'],'Сохранённый заголовок')
            self.assertEqual([dict(e,id=i) for i,e in enumerate(current['entries'][1:])],old['entries'])
            self.assertEqual(current['sha256'],file_hash(source))
            old_out=root/'old-ru.html';new_out=root/'new-ru.html'
            apply(before,old,old_out);apply(source,current,new_out)
            old_doc=BeautifulSoup(old_out.read_text(),'html.parser');new_doc=BeautifulSoup(new_out.read_text(),'html.parser')
            self.assertEqual(str(old_doc.body),str(new_doc.body))
            self.assertEqual(new_doc.title.get_text(),'Сохранённый заголовок')
            self.assertEqual(structure(BeautifulSoup(markup,'html.parser')),structure(new_doc))
    def test_reviewed_head_title_rejects_unbound_or_changed_source_and_extra_nodes(self):
        from copy import deepcopy
        with TemporaryDirectory() as td:
            root=Path(td);source,before,old,markup,pid,bound,evidence=self.head_title_fixture(root)
            with patch('build_private_review.REVIEWED_HEAD_TITLES',{pid:evidence}):
                for actual_binding,identity in ((None,pid),('c'*64,pid),(bound,None),(bound,'d'*24)):
                    with self.subTest(binding=actual_binding,page=identity):
                        self.assertEqual(choose([(old,actual_binding,'cloud')],source,bound,page_id=identity)[1],'no-compatible-edition')
                altered=deepcopy(old);altered['sha256']='e'*64
                self.assertEqual(choose([(altered,bound,'cloud')],source,bound,page_id=pid)[1],'no-compatible-edition')
                altered=deepcopy(old);altered['entries'][0]['id']=1
                self.assertEqual(choose([(altered,bound,'cloud')],source,bound,page_id=pid)[1],'no-compatible-edition')
                cases={
                    'changed title':markup.replace('保存された見出し','別の見出し'),
                    'changed body':markup.replace('<p>本文</p>','<p>別の本文</p>'),
                    'deleted body node':markup.replace('<p>本文</p>',''),
                    'added body node':markup.replace('</body>','<p>追加</p></body>'),
                    'title in body':markup.replace('<head><title>保存された見出し</title></head>','<head></head>').replace('<body>','<body><title>保存された見出し</title>'),
                    'nested title':markup.replace('<title>','<div><title>').replace('</title>','</title></div>'),
                    'two titles':markup.replace('</head>','<title>保存された見出し</title></head>'),
                    'split title':markup.replace('保存された見出し','保存された<!-- split -->見出し'),
                }
                for name,html in cases.items():
                    with self.subTest(name=name):
                        source.write_text(html,encoding='utf-8')
                        self.assertEqual(choose([(old,bound,'cloud')],source,bound,page_id=pid)[1],'no-compatible-edition')
    def test_reviewed_head_title_keeps_conflicting_editions_explicit(self):
        from copy import deepcopy
        with TemporaryDirectory() as td:
            root=Path(td);source,before,old,markup,pid,bound,evidence=self.head_title_fixture(root)
            other=deepcopy(old);other['entries'][0]['ru']='Другой текст'
            with patch('build_private_review.REVIEWED_HEAD_TITLES',{pid:evidence}):
                self.assertEqual(choose([(old,bound,'a'),(other,bound,'b')],source,bound,page_id=pid)[1],'conflicting-compatible-editions')
                first=choose([(old,bound,'z'),(old,bound,'a')],source,bound,page_id=pid)
                second=choose([(old,bound,'a'),(old,bound,'z')],source,bound,page_id=pid)
                self.assertEqual(first,second)
                self.assertEqual(first[0][2],'a')
    def test_review_preserves_original_navigation_and_assets(self):
        with TemporaryDirectory() as td:
            root=Path(td);source=root/'123.zip';source.write_bytes(b'original package')
            a='a'*24;b='b'*24;image='c'*24
            prefix='raw_import/example/clean/'
            data={f'pages/{a}.html':f'<html><body><p>日本語</p><a href="{b}.html">次</a><img src="../assets/{image}.gif"><a href="../assets/{image}.gif">Full size</a><area href="{b}.html"></body></html>'.encode(),
                  f'pages/{b}.html':b'<html><body>Unedited</body></html>',
                  f'assets/{image}.gif':b'GIF89aTEST'}
            rows=[{'url':'https://example.jp/'+p,'path':p,'sha256':sha(v)} for p,v in data.items()]
            m={'records':{r['url']:{'clean':r['path'],'sha256':'raw-'+r['path']} for r in rows}}
            zpath=root/'assembly.zip'
            with ZipFile(zpath,'w') as z:
                z.writestr('raw_import/assembly-report.json',json.dumps({'inputs':[{'file':'123.zip','sha256':file_hash(source)}],'cleanedHtml':2}))
                z.writestr('raw_import/example/manifest.json',json.dumps(m))
                z.writestr(prefix+'clean-manifest.json',json.dumps({'files':rows}))
                z.writestr(prefix+'assets/missing.svg',b'<svg/>')
                z.writestr('raw_import/example/raw/secret.bin',b'not for review')
                for p,v in data.items():z.writestr(prefix+p,v)
            src=root/'page.html';src.write_bytes(data[f'pages/{a}.html'])
            pack=packet(src)
            for e in pack['entries']:e['ru']='Перевод'
            args=(zpath,root,root/'export.zip',root/'cert.pem',root/'key.pem')
            out=root/'review.zip'
            from collections import defaultdict
            packets=defaultdict(list,{a:[(pack,'raw-pages/'+a+'.html','cloud')]})
            with patch('build_private_review.verified_packets',return_value=(packets,[])):
                report=build(*args,out)
                self.assertEqual([x['status'] for x in report['pages']],['translated','no-compatible-edition'])
                self.assertEqual(report['navigation'],{'localHtmlLinks':2,'missingLocalHtmlTargets':0,'conflictingEditions':0,'fragmentLinks':0,'resolvedFragments':0,'missingFragments':0,'textFragmentDirectives':0,'pagesWithMissingFragments':0})
                self.assertEqual(report['visual']['localAssetReferences'],2)
                self.assertEqual(report['visual']['missingLocalAssetTargets'],0)
                self.assertEqual(report['visual']['imageElements'],1)
                self.assertEqual(report['visual']['placeholderImages'],0)
                self.assertEqual(report['workload'],{'sourceNodes':2,'untranslatedNodes':0,'untranslatedHtml':1,'limitedUntranslatedHtml':0,'limitedUntranslatedNodes':0,'limitedTranslatedHtml':0,'limitedTranslatedNodes':0})
                with ZipFile(out) as z:
                    self.assertIn('Перевод',z.read(prefix+f'pages/{a}.html').decode())
                    self.assertIn('href="'+b+'.html"',z.read(prefix+f'pages/{a}.html').decode())
                    self.assertEqual(z.read(prefix+f'pages/{b}.html'),data[f'pages/{b}.html'])
                    self.assertEqual(z.read(prefix+f'assets/{image}.gif'),data[f'assets/{image}.gif'])
                    self.assertIn('OPEN-PRIVATE-REVIEW.html',z.namelist())
                    self.assertFalse(any('/raw/' in n for n in z.namelist()))
                repeat=root/'repeat.zip'
                self.assertEqual(build(*args,repeat),report)
                self.assertEqual(repeat.read_bytes(),out.read_bytes())
                with self.assertRaises(ValueError):build(*args,out)
                # A manifest-valid but missing local link must fail before output.
                broken=root/'broken.zip'
                with ZipFile(zpath) as z:
                    members={n:z.read(n) for n in z.namelist()}
                p=prefix+f'pages/{b}.html'
                members[p]=b'<a href="missing.html">missing</a>'
                cm=json.loads(members[prefix+'clean-manifest.json'])
                next(r for r in cm['files'] if r['path']==f'pages/{b}.html')['sha256']=sha(members[p])
                members[prefix+'clean-manifest.json']=json.dumps(cm).encode()
                with ZipFile(broken,'w') as z:
                    for n,v in members.items():z.writestr(n,v)
                with self.assertRaisesRegex(ValueError,'Local review HTML targets missing'):
                    build(broken,*args[1:],root/'broken-review.zip')
                self.assertFalse((root/'broken-review.zip').exists())
                source.write_bytes(b'changed source')
                with self.assertRaises(ValueError):build(*args,root/'bad.zip')
                self.assertFalse((root/'bad.zip').exists())
if __name__=='__main__':unittest.main()
