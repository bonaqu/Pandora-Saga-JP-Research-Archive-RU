import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from fan_navigation_dependency_report import priorities
from cloud_wayback import (fresh_state, fan_navigation_reference_priorities,
                          fan_navigation_coverage_priorities, choose_fan_navigation_coverage,
                          capture_order, capture_retry_ready, choose_capture,
                          high_value_replay)
from checkpoint_report import bind_report
from cloud_progress import snapshot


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
                    rows=[{'path':f'pages/{i}.html','url':f'https://{sc}source{i}.html','unresolvedLinks':[target,target,other,private,done,missing,login]} for i in range(count)]
                    rows.append({'path':'assets/style.css','unresolvedLinks':[missing]})
                    z.writestr('raw_import/'+folder+'/clean/clean-manifest.json',json.dumps({'files':rows}))
            state=fresh_state();state['privateTargets']=[private]
            for url,status in [(target,'retry'),(other,'pending'),(private,'pending'),(done,'accepted'),(login,'pending')]:
                state['queue'][url]={'scope':scope,'url':url,'status':status,'kind':'page','priority':15,'attempts':0}
            state['queue']['other-scope']={'scope':'blog.example.jp/other/','url':target,'status':'pending','kind':'page'}
            result=priorities(archive,state,'123')
            self.assertEqual(result['nonOfficialHtmlChecked'],3)
            self.assertEqual(result['nonOfficialScopesChecked'],2)
            self.assertEqual(result['rows'],[{'scope':scope,'url':target,'referenceCount':2}])
            self.assertEqual(result['version'],2)
            self.assertEqual(result['coverageRows'],[])
            with self.assertRaises(ValueError):priorities(archive,state,'not-a-run')

    def test_single_page_coverage_is_distinct_bounded_and_prefers_another_route(self):
        scope='blog.example.jp/account/';base='https://'+scope
        urls={name:base+name+'.html' for name in ('first','second','third','root','private','accepted','unqueued')}
        captured=base+'source.html';alias=captured.replace('https:','http:')
        state=fresh_state();state['privateTargets']=[urls['private']]
        for name,url in urls.items():
            if name=='unqueued':continue
            state['queue'][name]={'scope':scope,'url':url,'kind':'page','status':'accepted' if name=='accepted' else 'pending',
                                  'priority':5 if name=='root' else 15,'attempts':0}
        state['queue']['alias']={'scope':scope,'url':alias,'kind':'page','status':'pending','priority':6,'attempts':0}
        # A first candidate with one failed replay sorts after a fresh candidate;
        # the scheme-only alternative remains last even with its lower score.
        state['queue']['third']['attempts']=1
        foreign='https://blog.example.jp/other/guide.html'
        state['queue']['foreign']={'scope':scope,'url':foreign,'kind':'page','status':'pending','priority':6,'attempts':0}
        links=[*urls.values(),*urls.values(),alias,foreign]
        with TemporaryDirectory() as td:
            archive=Path(td)/'source.zip'
            with ZipFile(archive,'w') as z:
                z.writestr('raw_import/fan/manifest.json',json.dumps({'scope':scope}))
                z.writestr('raw_import/fan/clean/clean-manifest.json',json.dumps({'files':[
                    {'path':'pages/source.html','url':captured,'unresolvedLinks':links}]}))
            before=json.dumps(state,sort_keys=True)
            result=priorities(archive,state,'123')
            self.assertEqual(result['rows'],[])
            self.assertEqual(result['coverageRows'],[
                {'scope':scope,'url':urls[name],'referenceCount':1,'sourcePageCount':1} for name in ('first','second')])
            self.assertEqual(json.dumps(state,sort_keys=True),before)
            # With only one distinct route left, the alias remains a fallback.
            state['queue']['second']['status']='accepted';state['queue']['third']['status']='unresolved'
            self.assertEqual([r['url'] for r in priorities(archive,state,'123')['coverageRows']],[urls['first'],alias])

    def test_coverage_markers_preserve_guards_counts_and_queue_order(self):
        scope='blog.example.jp/account/';url='https://'+scope+'guide.html'
        def q(status='pending',kind='page',sc=scope,priority=15):
            return {'scope':sc,'url':url,'status':status,'kind':kind,'priority':priority,'attempts':1,'retryAfter':987,'stamp':'20101128'}
        state=fresh_state();state['queue']={'target':q('retry'),'accepted':q('accepted'),'rejected':q('rejected-topic'),
                'unresolved':q('unresolved'),'asset':q(kind='asset'),'foreign':q(sc='other.example.jp/'),'root':q(priority=5)}
        rows=[{'scope':scope,'url':url,'referenceCount':1,'sourcePageCount':1},
              {'scope':scope,'url':'https://'+scope+'not-queued.html','referenceCount':1,'sourcePageCount':1}]
        target=state['queue']['target'];before=target.copy();order=capture_order(('target',target))
        self.assertEqual(fan_navigation_coverage_priorities(state,rows),1)
        self.assertEqual(list(state['queue']),['target','accepted','rejected','unresolved','asset','foreign','root'])
        self.assertEqual(capture_order(('target',target)),order)
        self.assertEqual({k:v for k,v in target.items() if not k.startswith('fanNavigationCoverage')},before)
        self.assertNotIn('fanNavigationReferenceCount',target)
        self.assertEqual(target['fanNavigationCoverageReferenceCount'],1)
        # A marker cannot expand the high-value pool and manufacture a page slot.
        self.assertFalse(high_value_replay(target));self.assertFalse(capture_retry_ready(target,986))
        self.assertTrue(high_value_replay({**target,'fanNavigationReferenceCount':2}))
        for name in ('accepted','rejected','unresolved','asset','foreign','root'):
            self.assertNotIn('fanNavigationCoverageReferenceCount',state['queue'][name])
        state['privateTargets']=[url]
        self.assertEqual(fan_navigation_coverage_priorities(state,rows),0)
        self.assertNotIn('fanNavigationCoverageRank',target)
        for bad in (
            {**rows[0],'referenceCount':2},{**rows[0],'referenceCount':True},
            {**rows[0],'sourcePageCount':2},{**rows[0],'sourcePageCount':True},
            {**rows[0],'scope':'pandorasaga.com/'},{**rows[0],'url':'https://blog.example.jp/other/guide.html'},
            {**rows[0],'url':'https://'+scope+'login'},{**rows[0],'extra':1},
        ):
            with self.assertRaises(ValueError):fan_navigation_coverage_priorities(state,[bad])
        with self.assertRaises(ValueError):fan_navigation_coverage_priorities(state,rows+rows[:1])
        with self.assertRaises(ValueError):fan_navigation_coverage_priorities(state,rows+[{**rows[0],'url':'https://'+scope+'third.html'}])
        self.assertEqual(fan_navigation_coverage_priorities(state,[]),0)

    def test_coverage_uses_only_an_existing_fan_html_slot_and_ready_pair(self):
        def item(name,scope,kind='page',priority=15,rank=None):
            q={'scope':scope,'url':'https://'+scope+name,'kind':kind,'status':'pending','priority':priority,'attempts':0}
            if rank is not None:q.update(fanNavigationCoverageReferenceCount=1,fanNavigationCoverageRank=rank)
            return name,q
        official=item('official.html','pandorasaga.com/')
        normal=item('normal.html','normal.example.jp/',priority=6)
        asset=item('style.css','normal.example.jp/','asset',8)
        first=item('a-first.html','a.example.jp/',priority=100,rank=0)
        second=item('a-second.html','a.example.jp/',priority=100,rank=1)
        other=item('b-first.html','b.example.jp/',priority=101,rank=0)
        items=[official,normal,asset,first,second,other]
        for processed in (0,2):
            chosen=choose_capture(items,processed)
            self.assertEqual(choose_fan_navigation_coverage(items,chosen,set()),(chosen,False))
        chosen=choose_capture(items,1)
        self.assertEqual(chosen,normal)
        self.assertEqual(choose_fan_navigation_coverage(items,chosen,set()),(first,True))
        self.assertEqual(choose_fan_navigation_coverage(items,chosen,{'a.example.jp/'}),(other,True))
        self.assertEqual(choose_fan_navigation_coverage(items,chosen,{'a.example.jp/','b.example.jp/'}),(normal,False))
        self.assertEqual(choose_fan_navigation_coverage(items,chosen,set(),roots=True),(normal,False))
        first[1]['retryAfter']=987
        pending=[it for it in (normal,first,second) if capture_retry_ready(it[1],986)]
        self.assertEqual(choose_fan_navigation_coverage(pending,normal,set()),(second,True))
        self.assertEqual(choose_fan_navigation_coverage(pending,normal,{'a.example.jp/'}),(normal,False))

    def test_progress_separates_coverage_and_requires_exact_report_binding(self):
        scope='a.example.jp/'
        q={'scope':scope,'url':'https://'+scope+'page','kind':'page','status':'pending','priority':15,
           'fanNavigationCoverageReferenceCount':1,'fanNavigationCoverageRank':0}
        state=fresh_state();state['queue']={'candidate':q,'root':{**q,'priority':5}}
        with TemporaryDirectory() as td:
            root=Path(td);state_file=root/'state.json';report_file=root/'report.json'
            state_file.write_text(json.dumps(state),encoding='utf-8')
            report={'queueAfter':2,'statusCounts':{'pending':2},'sealedRun':'123','cleanPages':0,
                    'fanNavigationCoverageAttempts':1,'fanNavigationCoverageAttemptedScopes':1}
            report_file.write_text(json.dumps(report),encoding='utf-8')
            def progress():return snapshot(root,{}, {'groups':[],'asOf':'2026-12-05'})['cloud']
            old=progress();self.assertEqual(old['fanNavigationPrioritized'],0)
            self.assertEqual(old['fanNavigationCoveragePrioritized'],1);self.assertEqual(old['fanNavigationCoverageScopes'],1)
            self.assertNotIn('lastFanNavigationCoverageAttempts',old)
            self.assertTrue(bind_report(state_file,report_file))
            current=progress();self.assertEqual(current['lastFanNavigationCoverageAttempts'],1)
            self.assertEqual(current['lastFanNavigationCoverageAttemptedScopes'],1)
            state['queue']['candidate']['url']='https://'+scope+'changed'
            state_file.write_text(json.dumps(state),encoding='utf-8')
            self.assertNotIn('lastFanNavigationCoverageAttempts',progress())
            report['fanNavigationCoverageAttempts']=3
            report_file.write_text(json.dumps(report),encoding='utf-8');bind_report(state_file,report_file)
            with self.assertRaises(ValueError):progress()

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
