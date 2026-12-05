import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from fan_navigation_dependency_report import priorities
from cloud_wayback import (fresh_state, fan_navigation_reference_priorities,
                          capture_order, capture_retry_ready, choose_capture,
                          high_value_replay)


class FanNavigationPriorities(unittest.TestCase):
    def test_exact_scope_public_page_dependencies(self):
        scope='blog.example.jp/account/'
        target='https://blog.example.jp/account/guide.html'
        other='https://blog.example.jp/other/guide.html'
        private='https://blog.example.jp/account/private.html'
        done='https://blog.example.jp/account/done.html'
        missing='https://blog.example.jp/account/notqueued.html'
        login='https://blog.example.jp/account/login'
        with TemporaryDirectory() as td:
            archive=Path(td)/'source.zip'
            with ZipFile(archive,'w') as z:
                for folder,sc,count in [('fan',scope,2),('other','blog.example.jp/other/',1),('official','pandorasaga.com/',2)]:
                    z.writestr('raw_import/'+folder+'/manifest.json',json.dumps({'scope':sc}))
                    rows=[{'path':f'pages/{i}.html','unresolvedLinks':[target,target,other,private,done,missing,login]} for i in range(count)]
                    rows.append({'path':'assets/style.css','unresolvedLinks':[missing]})
                    z.writestr('raw_import/'+folder+'/clean/clean-manifest.json',json.dumps({'files':rows}))
            state=fresh_state();state['privateTargets']=[private]
            for url,status in [(target,'retry'),(other,'pending'),(private,'pending'),(done,'accepted'),(login,'pending')]:
                state['queue'][url]={'scope':scope,'url':url,'status':status,'kind':'page'}
            state['queue']['other-scope']={'scope':'blog.example.jp/other/','url':target,'status':'pending','kind':'page'}
            result=priorities(archive,state,'123')
            self.assertEqual(result['nonOfficialHtmlChecked'],3)
            self.assertEqual(result['nonOfficialScopesChecked'],2)
            self.assertEqual(result['rows'],[{'scope':scope,'url':target,'referenceCount':2}])
            with self.assertRaises(ValueError):priorities(archive,state,'not-a-run')

    def test_bounded_boost_does_not_seed_revive_or_skip_cooldown(self):
        scope='blog.example.jp/account/';url='https://blog.example.jp/account/guide.html'
        def q(status='pending',kind='page',sc=scope):
            return {'scope':sc,'url':url,'status':status,'kind':kind,'priority':15,'attempts':0,'retryAfter':987}
        state=fresh_state()
        state['queue']={'target':q('retry'),'accepted':q('accepted'),'rejected':q('rejected-topic'),
                        'unresolved':q('unresolved'),'asset':q(kind='asset'),'foreign':q(sc='other.example.jp/')}
        rows=[{'scope':scope,'url':url,'referenceCount':100},
              {'scope':scope,'url':'https://blog.example.jp/account/new.html','referenceCount':2}]
        self.assertEqual(fan_navigation_reference_priorities(state,rows),1)
        self.assertEqual(len(state['queue']),6)
        target=state['queue']['target']
        self.assertEqual(capture_order(('target',target))[0],11)
        self.assertEqual(capture_order(('target',target),page_bonus=False)[0],15)
        self.assertFalse(capture_retry_ready(target,986))
        self.assertTrue(capture_retry_ready(target,987))
        self.assertTrue(high_value_replay(target))
        fresh={**target,'url':'https://blog.example.jp/account/fresh.html','fanNavigationReferenceCount':0}
        target['attempts']=1
        self.assertEqual(choose_capture([('z',target),('a',fresh)],1)[0],'a')
        self.assertEqual(target['retryAfter'],987)
        for key in ('accepted','rejected','unresolved','asset','foreign'):
            self.assertNotIn('fanNavigationReferenceCount',state['queue'][key])
        state['privateTargets']=[url]
        self.assertEqual(fan_navigation_reference_priorities(state,rows),0)
        self.assertNotIn('fanNavigationReferenceCount',target)
        for bad in [
            {'scope':scope,'url':'https://blog.example.jp/other/guide.html','referenceCount':2},
            {'scope':'wikiwiki.jp/pandora/','url':'https://wikiwiki.jp/pandora/guide','referenceCount':2},
            {'scope':'pandorasaga.com/','url':'https://pandorasaga.com/guide.html','referenceCount':2},
            {'scope':scope,'url':'https://blog.example.jp/account/login','referenceCount':2},
            {'scope':scope,'url':url,'referenceCount':True},
        ]:
            with self.assertRaises(ValueError):fan_navigation_reference_priorities(state,[bad])
        with self.assertRaises(ValueError):fan_navigation_reference_priorities(state,rows+rows)


if __name__=='__main__':unittest.main()
