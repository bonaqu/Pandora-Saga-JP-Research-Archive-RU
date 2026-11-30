import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from visual_dependency_report import priorities,relative_path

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
if __name__=='__main__':unittest.main()
