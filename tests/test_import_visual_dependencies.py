import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from visual_dependency_report import priorities,relative_path,flat_style_rules

class VisualDependencies(unittest.TestCase):
    def test_exact_local_paths(self):
        self.assertEqual(relative_path('pages/a.html','../assets/main.css'),'assets/main.css')
        for ref in ('https://example.jp/a.css','//example.jp/a.css','../../outside.css','/assets/main.css',''):
            self.assertIsNone(relative_path('pages/a.html',ref))
    def test_cycle_union_and_checkpoint_filter(self):
        with TemporaryDirectory() as td:
            a=Path(td)/'test.zip'
            prefix='raw_import/official/clean/'
            sub='https://pandorasaga.com/img/sub.css'
            bg='http://pandorasaga.com/img/bg.png'
            accepted='https://pandorasaga.com/img/already.jpg'
            other='https://other.example/img/a.jpg'
            absent='https://pandorasaga.com/img/notqueued.jpg'
            rows=[{'path':'assets/main.css','unresolvedLinks':[sub,bg,accepted,other,absent]},
                  {'path':'assets/top.css','unresolvedLinks':[bg]}]
            with ZipFile(a,'w') as z:
                z.writestr('raw_import/official/manifest.json',json.dumps({'scope':'pandorasaga.com/'}))
                z.writestr(prefix+'assets/main.css','@import "top.css";')
                z.writestr(prefix+'assets/top.css','@import "main.css";')
                for i in range(6):
                    p='pages/'+str(i)+'.html'
                    rows.append({'path':p,'unresolvedLinks':[bg,bg] if i<5 else []})
                    z.writestr(prefix+p,'<link rel="stylesheet" href="../assets/main.css"><link rel="stylesheet" href="../assets/top.css">' if i<5 else '<p>no CSS</p>')
                z.writestr(prefix+'clean-manifest.json',json.dumps({'files':rows}))
            state={'queue':{u:{'url':u,'scope':'pandorasaga.com/','kind':'asset','status':status} for u,status in [(sub,'retry'),(bg,'pending'),(accepted,'accepted'),(other,'pending')]}}
            d=priorities(a,state,'123')
            self.assertEqual(d['officialHtmlChecked'],6)
            self.assertEqual({r['url']:(r['referenceCount'],r['directPages'],r['cssDependentPages']) for r in d['rows']},{bg:(5,5,5),sub:(5,0,5)})
    def test_wrong_scope_not_counted(self):
        with TemporaryDirectory() as td:
            a=Path(td)/'test.zip'
            with ZipFile(a,'w') as z:z.writestr('raw_import/other/manifest.json',json.dumps({'scope':'other.jp/'}))
            with self.assertRaises(ValueError):priorities(a,{'queue':{}},'123')
    def test_selectors_union_direct_references_and_unknown_fallbacks(self):
        with TemporaryDirectory() as td:
            a=Path(td)/'test.zip';root='raw_import/official/';prefix=root+'clean/'
            base='http://pandorasaga.com/img/'
            urls={name:base+name+'.png' for name in ('common','rare','absent','hover','pseudo','structure','quirks','imported')}
            sub=base+'missing.css'
            raw='''@charset "UTF-8"; @import "missing.css";
            body {background:url(common.png)} .job {background:url(rare.png)}
            .job, .another {border-image:url(rare.png)}
            .no-such-element {background:url(absent.png)}
            a:hover {background:url(hover.png)}
            input:checked {background:url(pseudo.png)}
            table > tbody > tr .cell {background:url(structure.png)}
            .UPPER#MIXED {background:url(quirks.png)}'''
            rows=[{'path':'assets/main.css','unresolvedLinks':list(urls.values())[:-1]+[sub]},
                  {'path':'assets/top.css','unresolvedLinks':[urls['imported']]}]
            records={base+'main.css':{'format':'css','clean':'assets/main.css','raw':'raw/main.bin','actual':base+'main.css'},
                     base+'top.css':{'format':'css','clean':'assets/top.css','raw':'raw/top.bin','actual':base+'top.css'}}
            with ZipFile(a,'w') as z:
                z.writestr(root+'manifest.json',json.dumps({'scope':'pandorasaga.com/','records':records}))
                z.writestr(root+'raw/main.bin',raw)
                z.writestr(root+'raw/top.bin','.job {background:url(imported.png)}')
                z.writestr(prefix+'assets/main.css','@import "top.css";')
                z.writestr(prefix+'assets/top.css','@import "main.css";')
                for i in range(6):
                    p='pages/'+str(i)+'.html';rows.append({'path':p,'unresolvedLinks':[urls['rare']] if i in (0,5) else []})
                    z.writestr(prefix+p,'<html><head><link rel="stylesheet" href="../assets/main.css"></head><body><div class="'+('job' if i<2 else 'normal')+'"></div><div class="upper" id="mixed"></div><table><tr><td class="cell">text</td></tr></table></body></html>')
                z.writestr(prefix+'clean-manifest.json',json.dumps({'files':rows}))
            state={'queue':{u:{'url':u,'scope':'pandorasaga.com/','kind':'asset','status':'pending'} for u in [*urls.values(),sub]}}
            d=priorities(a,state,'123');byurl={r['url']:r for r in d['rows']}
            self.assertEqual(d['version'],2)
            self.assertEqual(byurl[urls['common']]['priorityReferenceCount'],6)
            rare=byurl[urls['rare']]
            self.assertEqual((rare['referenceCount'],rare['directPages'],rare['cssDependentPages'],rare['selectorMatchedPages'],rare['cssUncertainPages'],rare['priorityReferenceCount']),(6,2,6,2,0,3))
            self.assertEqual(byurl[urls['imported']]['selectorMatchedPages'],2)
            self.assertEqual(byurl[urls['absent']]['priorityReferenceCount'],0)
            for u in (urls['hover'],urls['pseudo'],urls['structure'],urls['quirks'],sub):
                self.assertEqual((byurl[u]['cssUncertainPages'],byurl[u]['priorityReferenceCount']),(6,6))
    def test_narrow_parser_never_claims_conditional_or_malformed_nonmatches(self):
        self.assertEqual(flat_style_rules('/* { */ @charset "UTF-8"; @import "other.css"; .box[data-title="}"] {content:"{;\\\"}";background:url("a;}.png")}'),[('.box[data-title="}"]','content:"{;\\\"}";background:url("a;}.png")')])
        for css in ('@media screen {.missing {background:url(a.png)}}',
                    '.box/* compound selector */.wide {background:url(a.png)}',
                    '@font-face {src:url(a.woff)}',
                    '.missing:hover {color:red} @supports(display:grid){.x{background:url(a.png)}}',
                    '.x {background:url(a.png)', '/* unclosed', '.x {content:"unclosed}',
                    '.escaped\\:state {background:url(a.png)}', '.x .nested { .x{background:url(a.png)}}'):
            self.assertIsNone(flat_style_rules(css))
if __name__=='__main__':unittest.main()
