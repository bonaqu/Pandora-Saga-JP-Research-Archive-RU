import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from fan_visual_dependency_report import priorities

class FanVisualPriorities(unittest.TestCase):
    def test_exact_scope_and_shared_css_cycle(self):
        with TemporaryDirectory() as td:
            a=Path(td)/'test.zip'
            u='https://cdn.example.jp/bg.png';private='https://cdn.example.jp/private.png'
            sc='fan.example.jp/';other='other.example.jp/'
            with ZipFile(a,'w') as z:
                for folder,scope,count in [('fan',sc,2),('other',other,1)]:
                    prefix='raw_import/'+folder+'/clean/'
                    z.writestr('raw_import/'+folder+'/manifest.json',json.dumps({'scope':scope}))
                    rows=[]
                    for i in range(count):
                        p='pages/'+str(i)+'.html'
                        z.writestr(prefix+p,'<link rel="stylesheet" href="../assets/a.css">')
                        rows.append({'path':p,'unresolvedLinks':[u,u,private]})
                    for p,body in [('assets/a.css','@import "b.css";'),('assets/b.css','@import "a.css";')]:
                        z.writestr(prefix+p,body);rows.append({'path':p,'unresolvedLinks':[u,private]})
                    z.writestr(prefix+'clean-manifest.json',json.dumps({'files':rows}))
            state={'privateTargets':[private],'queue':{s+url:{'scope':s,'url':url,'status':'retry','kind':'asset'} for s in (sc,other) for url in (u,private)}}
            d=priorities(a,state,'123')
            self.assertEqual(d['nonOfficialHtmlChecked'],3)
            self.assertEqual(d['nonOfficialScopesChecked'],2)
            self.assertEqual(d['rows'],[{'scope':sc,'url':u,'referenceCount':2,'directPages':2,'cssDependentPages':2}])
            with self.assertRaises(ValueError):priorities(a,state,'invalid')
if __name__=='__main__':unittest.main()
