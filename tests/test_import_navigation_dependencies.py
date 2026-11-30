import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from navigation_dependency_report import priorities

class NavigationPriorities(unittest.TestCase):
    def test_exact_eligible_page_counts(self):
        with TemporaryDirectory() as td:
            a=Path(td)/'test.zip'
            u='https://pandorasaga.com/index.action'
            private='https://pandorasaga.com/hidden.html'
            accepted='https://pandorasaga.com/done.html'
            other='https://other.jp/index.html'
            login='https://pandorasaga.com/login'
            missing='https://pandorasaga.com/notqueued.html'
            rows=[{'path':f'pages/{i}.html','unresolvedLinks':[u,u,private,accepted,other,login,missing] if i<5 else []} for i in range(6)]
            with ZipFile(a,'w') as z:
                z.writestr('raw_import/official/manifest.json',json.dumps({'scope':'pandorasaga.com/'}))
                z.writestr('raw_import/official/clean/clean-manifest.json',json.dumps({'files':rows}))
            state={'privateTargets':[private],'queue':{u:{'url':u,'scope':'pandorasaga.com/','kind':'page','status':status} for u,status in [(u,'retry'),(private,'pending'),(accepted,'accepted'),(other,'pending'),(login,'pending')]}}
            d=priorities(a,state,'123')
            self.assertEqual(d['officialHtmlChecked'],6)
            self.assertEqual(d['rows'],[{'url':u,'referenceCount':5}])
            with self.assertRaises(ValueError):priorities(a,state,'invalid')
if __name__=='__main__':unittest.main()
