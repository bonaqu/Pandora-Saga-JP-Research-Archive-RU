import json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from cloud_wayback import *
from bs4 import BeautifulSoup
class CloudTests(unittest.TestCase):
    def coverage_fixture(self,directory,fan_prioritized=True):
        root=Path(directory)
        args=SimpleNamespace(state=root/'state.json',report=root/'report.json',output=root/'raw',package=root/'package.zip',mode='all_jp_sources',url=None,retain=False,budget=5,index_pages=1,index_limit=10)
        state=fresh_state();seed_mode(state,args.mode)
        for q in state['queue'].values():q['status']='rejected-language'
        state['index']={q['scope']:{'complete':True} for q in state['queue'].values()}
        specs=[('normal','normal.example.jp/','page',6),('official','pandorasaga.com/','page',10),
               ('style.css','normal.example.jp/','asset',8),('first','a.example.jp/','page',100),
               ('fallback','a.example.jp/','page',100),('first','b.example.jp/','page',200),('first','c.example.jp/','page',300)]
        urls={}
        for name,scope,kind,priority in specs:
            u='https://'+scope+name;self.assertTrue(queue_add(state,u,'20101128',kind,scope,'internal:fixture',priority))
            urls[(scope,name)]=u
        state['verifiedScopes']=['normal.example.jp/','pandorasaga.com/']
        state['index'].update({scope:{'complete':scope!='normal.example.jp/'} for _,scope,_,_ in specs})
        doc={'version':2,'rows':[{'scope':'normal.example.jp/','url':urls[('normal.example.jp/','normal')],'referenceCount':2}] if fan_prioritized else [],
             'coverageRows':[{'scope':scope,'url':urls[(scope,name)],'referenceCount':1,'sourcePageCount':1}
                             for scope,name in [('a.example.jp/','first'),('a.example.jp/','fallback'),('b.example.jp/','first'),('c.example.jp/','first')]]}
        original_read=Path.read_text
        def read_text(path,*a,**kw):
            if path==ROOT/'data/fan-navigation-priorities.json':return json.dumps(doc)
            return original_read(path,*a,**kw)
        save(args.state,state)
        return args,state,urls,patch.object(Path,'read_text',read_text)

    def test_sparse_coverage_cannot_expand_preindex_lanes(self):
        for kind in ('asset','page','empty'):
            class Halted:
                requests=0
                def __init__(self):self.events=[]
                def get(self,url):
                    self.requests+=1;_,u=snapshot_parts(url);self.events.append(('replay',u))
                    if kind=='page' and self.requests==1:raise TimeoutError('fixture connection timed out')
                    raise StopImport('HTTP 503; stopped safely')
                def index(self,params):
                    self.requests+=1;self.events.append(('CDX',params['url']))
                    raise StopImport('CDX HTTP 503; stopped safely')
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as d:
                args,state,urls,priorities=self.coverage_fixture(d,fan_prioritized=False)
                if kind!='empty':
                    filename='official-visual-priorities.json' if kind=='asset' else 'official-navigation-priorities.json'
                    document=json.loads((ROOT/'data'/filename).read_text(encoding='utf-8'))
                    rows=[r for r in document['rows'] if kind=='page' or r.get('priorityReferenceCount',r['referenceCount'])>=5]
                    selected=[r['url'] for r in rows[:2 if kind=='page' else 1]];scope='pandorasaga.com/'
                    for index,url in enumerate(selected):
                        queue_add(state,url,'20101128',kind,scope,'internal:fixture',15)
                        state['queue'][key(scope+'|'+url)].update(status='pending',priority=6 if index==0 else 15,attempts=0)
                    if kind=='page':args.budget=10
                    save(args.state,state)
                fetch=Halted()
                with priorities:summary=run(args,fetch)
                expected=[('CDX','normal.example.jp/')] if kind=='empty' else [('replay',url) for url in selected]
                self.assertEqual(fetch.events,expected);self.assertEqual(summary['requests'],len(expected))
                self.assertEqual(summary['priorityReplayBeforeIndex'],0 if kind=='empty' else len(selected))
                self.assertEqual(summary['fanNavigationCoverageAttempts'],0)

    def test_sparse_coverage_limit_survives_preindex_and_final_phase(self):
        class Fake:
            requests=0
            def __init__(self):self.events=[]
            def get(self,url):
                if self.requests>=5:raise StopImport('request budget reached')
                self.requests+=1;_,u=snapshot_parts(url);self.events.append(u)
                raise TimeoutError('fixture connection timed out')
            def index(self,params):
                if self.requests>=5:raise StopImport('request budget reached')
                self.requests+=1;self.events.append('CDX:'+params['url']);return [],None
        with tempfile.TemporaryDirectory() as d:
            args,state,urls,priorities=self.coverage_fixture(d)
            before=set(state['queue']);fetch=Fake()
            with priorities:summary=run(args,fetch)
            self.assertEqual(fetch.events,[urls[('a.example.jp/','first')],'CDX:normal.example.jp/',
                                          urls[('pandorasaga.com/','official')],urls[('b.example.jp/','first')],urls[('normal.example.jp/','style.css')]])
            self.assertEqual(summary['requests'],5)
            self.assertEqual(summary['priorityReplayBeforeIndex'],1)
            self.assertEqual(summary['fanNavigationCoverageAttempts'],2)
            self.assertEqual(summary['fanNavigationCoverageAttemptedScopes'],2)
            saved=json.loads(args.state.read_text());self.assertEqual(set(saved['queue']),before)
            for name in ('fallback',):
                q=next(q for q in saved['queue'].values() if q['url']==urls[('a.example.jp/',name)])
                self.assertEqual(q['attempts'],0)
            q=next(q for q in saved['queue'].values() if q['url']==urls[('c.example.jp/','first')])
            self.assertEqual(q['attempts'],0)
            for scope in ('a.example.jp/','b.example.jp/'):
                q=next(q for q in saved['queue'].values() if q['url']==urls[(scope,'first')])
                self.assertEqual(q['attempts'],1);self.assertEqual(q['stamp'],'20101128')
                self.assertEqual(q['status'],'retry');self.assertGreater(q['retryAfter'],0)
                self.assertEqual(q['fanNavigationCoverageReferenceCount'],1)
                self.assertNotIn('fanNavigationReferenceCount',q)
            self.assertFalse(args.package.exists())

    def test_sparse_coverage_preserves_service_stop_cooldown_and_budget(self):
        for stop_at in ('replay','availability','budget'):
            class Halted:
                requests=0
                def get(self,url):
                    if stop_at=='budget':raise StopImport('request budget reached')
                    self.requests+=1;raise StopImport('HTTP 503; stopped safely')
                def availability(self,url,stamp):
                    self.requests+=1;raise StopImport('Availability HTTP 503; stopped safely')
                def index(self,params):
                    self.requests+=1;raise AssertionError('CDX after stop')
            class NoNetwork:
                requests=0
                def get(self,url):
                    self.requests+=1;raise AssertionError('replay during service cooldown')
                def index(self,params):
                    self.requests+=1;raise AssertionError('CDX during service cooldown')
                def availability(self,url,stamp):
                    self.requests+=1;raise AssertionError('lookup during service cooldown')
            with self.subTest(stop_at=stop_at),tempfile.TemporaryDirectory() as d:
                args,state,urls,priorities=self.coverage_fixture(d)
                if stop_at=='availability':
                    q=next(q for q in state['queue'].values() if q['url']==urls[('a.example.jp/','first')])
                    q.update(status='retry',attempts=1,reason='HTTP 404',retryAfter=0)
                    save(args.state,state)
                with priorities:
                    result=run(args,Halted())
                    self.assertEqual(result['requests'],0 if stop_at=='budget' else 1)
                    self.assertEqual(result['fanNavigationCoverageAttempts'],int(stop_at=='replay'))
                    self.assertEqual(result['fanNavigationCoverageAttemptedScopes'],int(stop_at=='replay'))
                    saved=json.loads(args.state.read_text())
                    for ident,q in state['queue'].items():
                        self.assertEqual(saved['queue'][ident]['attempts'],q['attempts'])
                        self.assertEqual(saved['queue'][ident]['stamp'],q['stamp'])
                    if stop_at!='budget':
                        self.assertTrue(result['serviceCooldownActive'])
                        again=run(args,NoNetwork())
                        self.assertEqual(again['requests'],0);self.assertEqual(again['fanNavigationCoverageAttempts'],0)
                        self.assertEqual(again['serviceRetryAfter'],result['serviceRetryAfter'])
                    self.assertFalse(args.package.exists())

    def test_reviewed_registration_raster_seed_identity_and_modes(self):
        urls={'http://pandorasaga.com/img/index/regist.gif','https://pandorasaga.com/img/index/regist.gif'}
        provenance='reviewed-static:registration-image'
        for mode in ('official_portal','bootstrap','all_jp_sources'):
            state=fresh_state();seed_mode(state,mode)
            selected=[q for q in state['queue'].values() if q.get('provenance')==provenance]
            self.assertEqual({q['url'] for q in selected},urls)
            for q in selected:
                self.assertEqual((q['kind'],q['scope'],q['stamp'],q['priority']),('asset','pandorasaga.com/','20101128',8))
                self.assertFalse(q['externalAsset'])
                q.update(status='retry',attempts=4,stamp='20140804000000',retryAfter=9999999999,reason='HTTP 404')
            before=json.dumps(selected,sort_keys=True)
            seed_mode(state,mode)
            self.assertEqual(json.dumps([q for q in state['queue'].values() if q.get('provenance')==provenance],sort_keys=True),before)
        for mode in ('notice_6729','fan_sites_55','guilds_and_blogs','forums_and_bbs','discover_new_jp_sites','custom'):
            state=fresh_state();seed_mode(state,mode,'https://test.jp/' if mode=='custom' else None)
            self.assertFalse(any(q.get('provenance')==provenance for q in state['queue'].values()))

    def test_reviewed_registration_raster_does_not_open_other_urls_or_roles(self):
        url='https://pandorasaga.com/img/index/regist.gif';provenance='reviewed-static:registration-image'
        self.assertTrue(excluded(url));self.assertTrue(skip(url))
        self.assertTrue(queue_add(fresh_state(),url,kind='asset',scope_hint='pandorasaga.com/',provenance=provenance))
        for kind,scope,source in [('page','pandorasaga.com/',provenance),('asset','other.example.jp/',provenance),
                                  ('asset',None,provenance),('asset','pandorasaga.com/','internal:fixture'),
                                  ('asset','pandorasaga.com/','reviewed-static:registration-image-extra')]:
            self.assertFalse(queue_add(fresh_state(),url,kind=kind,scope_hint=scope,provenance=source))
        for bad in (url+'?action=login',url+'?x=1',url+'#fragment',url.replace('.gif','.png'),
                    url.replace('/img/index/','/mypage/'),url.replace('pandorasaga.com','news.pandorasaga.com'),
                    url.replace('pandorasaga.com','other.example.jp'),url.replace('pandorasaga.com','pandorasaga.com:443'),
                    'https://pandorasaga.com/login','https://pandorasaga.com/getloginimage'):
            self.assertFalse(queue_add(fresh_state(),bad,kind='asset',scope_hint='pandorasaga.com/',provenance=provenance),bad)
        state=fresh_state();state['privateTargets']=[url]
        self.assertFalse(queue_add(state,url,kind='asset',scope_hint='pandorasaga.com/',provenance=provenance))

    def test_reviewed_registration_raster_availability_is_exact_only(self):
        stamp='20101128000000';url='https://pandorasaga.com/img/index/regist.gif'
        def payload(target):return {'archived_snapshots':{'closest':{'available':True,'status':'200','timestamp':stamp,'url':'https://web.archive.org/web/'+stamp+'/'+target}}}
        self.assertEqual(availability_capture(payload(url),url),stamp)
        for target in (url+'?action=login',url.replace('https:','http:'),url.replace('pandorasaga.com','other.example.jp'),url.replace('.gif','.png')):
            self.assertIsNone(availability_capture(payload(target),url))
        for bad in ('https://pandorasaga.com/login','https://other.example.jp/img/index/regist.gif'):
            self.assertIsNone(availability_capture(payload(bad),bad))

    def test_reviewed_registration_raster_runs_in_existing_budget_and_cooldown(self):
        import base64
        urls={'http://pandorasaga.com/img/index/regist.gif','https://pandorasaga.com/img/index/regist.gif'}
        provenance='reviewed-static:registration-image'
        raw=base64.b64decode('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7')
        class Fake:
            requests=0
            def get(self,url):
                if self.requests>=2:raise StopImport('request budget reached')
                self.requests+=1;stamp,u=snapshot_parts(url)
                if u not in urls:raise AssertionError('unexpected URL')
                return raw,'image/gif',None,url,'20101128000000',u
            def index(self,params):self.requests+=1;raise AssertionError('unexpected CDX request')
        class NoNetwork:
            requests=0
            def get(self,url):self.requests+=1;raise AssertionError('unexpected request')
            def index(self,params):self.requests+=1;raise AssertionError('unexpected CDX request')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);args=SimpleNamespace(state=root/'state.json',report=root/'report.json',output=root/'raw',package=root/'package.zip',mode='official_portal',url=None,retain=False,budget=2,index_pages=1,index_limit=10)
            state=fresh_state();seed_mode(state,args.mode)
            for q in state['queue'].values():
                if q.get('provenance')!=provenance:q.update(status='accepted',retained=True)
            state['verifiedScopes']=['pandorasaga.com/'];state['index']['pandorasaga.com/']={'complete':True}
            self.assertEqual({q['url'] for q in state['queue'].values() if q['status']=='pending'},urls)
            for q in state['queue'].values():
                if q.get('provenance')!=provenance:q['status']='rejected-language'
            state['verifiedScopes']=[];save(args.state,state)
            unverified=run(args,NoNetwork());self.assertEqual(unverified['requests'],0);self.assertEqual(unverified['verifiedScopes'],0)
            for q in state['queue'].values():
                if q.get('provenance')!=provenance:q['status']='accepted'
            state['verifiedScopes']=['pandorasaga.com/']
            record_service_stop(state,StopImport('HTTP 503; stopped safely'),time.time());save(args.state,state)
            paused=run(args,NoNetwork());self.assertEqual(paused['requests'],0);self.assertTrue(paused['serviceCooldownActive'])
            state=json.loads(args.state.read_text());state['serviceRetryAfter']=0;save(args.state,state)
            fetch=Fake();result=run(args,fetch)
            self.assertEqual(result['requests'],2);self.assertEqual(result['acceptedThisRun'],{'image':2})
            self.assertEqual({r['url'] for r in result['captures']},urls)
            resumed=run(args,NoNetwork());self.assertEqual(resumed['requests'],0)
            # A later custom official-page run does not inherit this exception.
            state=json.loads(args.state.read_text())
            args.mode='custom';args.url='http://pandorasaga.com/'
            queue_add(state,args.url,provenance='custom')
            for q in state['queue'].values():
                q.update(status='pending' if q.get('provenance')==provenance else 'accepted',retained=True)
            save(args.state,state)
            custom=run(args,NoNetwork());self.assertEqual(custom['requests'],0)

    def test_reviewed_registration_raster_rejects_redirects_and_nonimage_payloads(self):
        import base64
        raw=base64.b64decode('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7')
        provenance='reviewed-static:registration-image'
        for body,mime,change,fmt,scheme_only in ((raw,'image/gif',lambda u:u+'?action=login','image','false'),
                                 (raw,'image/gif',lambda u:u.replace('https:','http:') if u.startswith('https:') else u.replace('http:','https:'),'image','true'),
                                 (b'a{color:red}','text/css',lambda u:u,'css','false'),(b'<svg/>','image/svg+xml',lambda u:u,'svg-inert','false')):
            class Fake:
                requests=0
                def get(self,url):
                    if self.requests>=2:raise StopImport('request budget reached')
                    self.requests+=1;_,u=snapshot_parts(url)
                    return body,mime,None,url,'20101128000000',change(u)
                def index(self,params):self.requests+=1;raise AssertionError('unexpected CDX request')
            with tempfile.TemporaryDirectory() as d:
                root=Path(d);args=SimpleNamespace(state=root/'state.json',report=root/'report.json',output=root/'raw',package=root/'package.zip',mode='official_portal',url=None,retain=False,budget=2,index_pages=1,index_limit=10)
                state=fresh_state();seed_mode(state,args.mode)
                for q in state['queue'].values():
                    if q.get('provenance')!=provenance:q.update(status='accepted',retained=True)
                state['verifiedScopes']=['pandorasaga.com/'];state['index']['pandorasaga.com/']={'complete':True};save(args.state,state)
                result=run(args,Fake())
                self.assertEqual(result['requests'],2)
                self.assertEqual(result['acceptedThisRun'],{})
                self.assertFalse(args.package.exists())
                selected=[q for q in json.loads(args.state.read_text())['queue'].values() if q.get('provenance')==provenance]
                self.assertEqual(len(selected),2)
                self.assertTrue(all(q['status']=='retry' and 'reviewed static raster' in q['reason'] for q in selected))
                expected='reviewed static raster changed URL or payload type; format='+fmt+'; same-static-path-other-scheme='+scheme_only
                self.assertEqual({q['reason'] for q in selected},{expected})

    def test_reviewed_raster_diagnostic_is_bounded_and_never_contains_actual_url(self):
        requested='http://pandorasaga.com/img/index/regist.gif'
        changed='https://outside.example.jp/response?token=private-value'
        reason=reviewed_static_raster_rejection(requested,changed,'untrusted-format-private-value')
        self.assertEqual(reason,'reviewed static raster changed URL or payload type; format=other; same-static-path-other-scheme=false')
        self.assertNotIn(changed,reason);self.assertNotIn('private-value',reason)
        for changed in (requested,requested.replace('http:','https:')+'?x=1',requested.replace('http:','https:')+'#fragment',
                        requested.replace('pandorasaga.com','pandorasaga.com:443'),requested.replace('http:','ftp:')):
            self.assertTrue(reviewed_static_raster_rejection(requested,changed,'image').endswith('=false'))

    def test_reviewed_raster_reason_follows_observed_capture_lifecycle(self):
        import base64
        raw=base64.b64decode('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7')
        url='http://pandorasaga.com/img/index/regist.gif';provenance='reviewed-static:registration-image'
        observed='reviewed static raster changed URL or payload type; format=css; same-static-path-other-scheme=false'
        for mode in ('budget','availability','timeout','success'):
            class Fake:
                def __init__(self):self.requests=0;self.calls=[]
                def get(self,replay_url):
                    self.calls.append('replay')
                    if mode=='budget':raise StopImport('request budget reached')
                    self.requests+=1
                    if mode=='timeout':raise TimeoutError('fixture connection timed out')
                    _,actual=snapshot_parts(replay_url)
                    return raw,'image/gif',None,replay_url,'20101128000000',actual
                def availability(self,target,stamp):
                    self.calls.append('availability')
                    raise StopImport('request budget reached')
                def index(self,params):
                    self.requests+=1;self.calls.append('index');raise AssertionError('unexpected CDX request')
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as d:
                root=Path(d);args=SimpleNamespace(state=root/'state.json',report=root/'report.json',output=root/'raw',package=root/'package.zip',mode='official_portal',url=None,retain=False,budget=2,index_pages=1,index_limit=10)
                state=fresh_state();seed_mode(state,args.mode)
                for q in state['queue'].values():q.update(status='accepted',retained=True)
                # Availability is eligible only after a later 404/nonhistorical
                # failure, which has already replaced any old payload reason.
                prior_reason='HTTP 404' if mode=='availability' else observed
                selected=state['queue'][key('pandorasaga.com/|'+url)]
                selected.update(status='retry',attempts=1,reason=prior_reason)
                state['verifiedScopes']=['pandorasaga.com/'];state['index']['pandorasaga.com/']={'complete':True};save(args.state,state)
                fetch=Fake();result=run(args,fetch);saved=json.loads(args.state.read_text())['queue'][key('pandorasaga.com/|'+url)]
                self.assertEqual(fetch.calls,['availability' if mode=='availability' else 'replay'])
                if mode in ('budget','availability'):
                    self.assertEqual(result['requests'],0);self.assertEqual(saved['attempts'],1)
                    self.assertEqual(saved['reason'],prior_reason);self.assertEqual(saved['status'],'retry')
                elif mode=='timeout':
                    self.assertEqual(result['requests'],1);self.assertEqual(saved['reason'],'fixture connection timed out')
                    self.assertNotIn('format=',saved['reason']);self.assertEqual(saved['networkFailures'],1)
                else:
                    self.assertEqual(result['requests'],1);self.assertEqual(result['acceptedThisRun'],{'image':1})
                    self.assertEqual(saved['status'],'accepted');self.assertNotIn('reason',saved)
                if mode!='success':self.assertFalse(args.package.exists())
    def test_zoome_tag_boundary_and_discovery(self):
        u='http://www.zoome.jp/combine_tag_combine_list?q_tag=pandorasaga'
        self.assertEqual(safe_scope(u),'www.zoome.jp/')
        self.assertEqual(zoome_page_kind(u+'&order=2'),'tag')
        self.assertEqual(zoome_page_kind('http://www.zoome.jp/combine_tag_combine_list?q_tag=%A5%D1%A5%F3%A5%C9%A5%E9%A5%B5%A1%BC%A5%AC&order=1'),'tag')
        for bad in ('http://www.zoome.jp/theme_tag_combine_list?theme_l_id=23','http://www.zoome.jp/','http://www.zoome.jp/combine_tag_combine_list?q_tag=MMORPG',u+'&q_tag=MMORPG',u+'&session=secret','http://zoome.jp/user/'):
            self.assertIsNone(safe_scope(bad))
            self.assertFalse(within(bad,'www.zoome.jp/','page'))
        soup=BeautifulSoup('<html><head><title>動画カテゴリ</title><link rel="stylesheet" href="/css/zoome.css"></head><body><aside><a href="/theme_tag_combine_list?theme_l_id=23">パンドラサーガ</a><img src="/ad.gif"></aside><div class="tagdetail_header">タグ：pandorasagaのクリップ</div><div class="tagdetail_body"><a href="'+u+'&amp;order=2">次</a><a href="http://zoome.jp/user/diary/1">PvP</a><a href="http://zoome.jp/user/">ユーザー</a><img src="/mcthumb?service=diary&amp;id1=1&amp;id2=2&amp;t=t2_1"><img src="https://ads.example.jp/ad.png"></div></body></html>','html.parser')
        self.assertTrue(relevant(soup,u,False))
        v=discovery_view(soup,u)
        self.assertEqual(set(zoome_candidates(v,u)),{'http://zoome.jp/user/diary/1'})
        self.assertEqual(set(zoome_links(v,u)),{(u+'&order=2','page'),('http://www.zoome.jp/css/zoome.css','asset'),('http://www.zoome.jp/mcthumb?service=diary&id1=1&id2=2&t=t2_1','asset')})
        soup.select_one('.tagdetail_header').decompose()
        self.assertFalse(relevant(soup,u,True))
        self.assertFalse(relevant(soup,'http://www.zoome.jp/theme_tag_combine_list?theme_l_id=23',True))
        self.assertEqual(safe_scope('http://zoome.jp/user/diary/1'),'zoome.jp/user/diary/1')
    def test_zoome_quarantine_preserves_archives_and_independent_seeds(self):
        state=fresh_state()
        root='http://www.zoome.jp/combine_tag_combine_list?q_tag=pandorasaga'
        wrong='http://www.zoome.jp/theme_tag_combine_list?theme_l_id=23'
        def add(url,status,parent,kind='page',**kw):
            state['queue'][url]=dict(url=url,status=status,provenance=parent,scope='www.zoome.jp/',kind=kind,**kw)
        add(root,'accepted','registry:071',format='html',sha256='a'*64,retained=True)
        add(wrong,'accepted','internal:'+key(root),format='html',sha256='b'*64,retained=True)
        add(root+'&order=2','pending','internal:'+key(root))
        add('http://zoome.jp/user/diary/1','pending','link:'+key(root))
        add('http://zoome.jp/other/diary/2','pending','link:'+key(wrong))
        add('http://www.zoome.jp/faq','retry','internal:'+key(root))
        add('http://example.jp/game','pending','registry:123')
        state['index']['www.zoome.jp/']={}
        doc={'version':1,'scope':'www.zoome.jp/','retainedSource':root,'reviewedUnrelated':[{'url':wrong,'sha256':'b'*64}],'retainedAssetUrls':[]}
        self.assertEqual(zoome_topic_audit(state,doc),{'quarantined':1,'removedUnverifiedDiscoveries':2,'resetIndexes':1})
        self.assertTrue(state['queue'][wrong]['retained'])
        self.assertEqual(state['queue'][wrong]['status'],'rejected-topic')
        self.assertIn('http://zoome.jp/user/diary/1',state['queue'])
        self.assertIn('http://example.jp/game',state['queue'])
        self.assertEqual(zoome_topic_audit(state,doc),{'quarantined':0,'removedUnverifiedDiscoveries':0,'resetIndexes':0})

    def test_slmoon_mixed_blog_title_and_discovery(self):
        u='https://slmoon.blog21.fc2.com/blog-entry-596.html'
        wrong=BeautifulSoup('<html><title>別のゲーム</title><body><aside>パンドラサーガ</aside><div id="center"><div class="ently_outline"><h2 class="ently_title">別のゲーム</h2></div></div></body></html>','html.parser')
        self.assertFalse(relevant(wrong,u,True))
        good=BeautifulSoup('<html><head><title>パンドラサーガ</title><link rel="stylesheet" href="https://static.fc2.com/style.css"></head><body><aside><a href="/blog-category-999.html">パンドラサーガ</a></aside><div id="center"><div class="ently_outline"><h2 class="ently_title">パンドラサーガ</h2><a href="/blog-category-95.html">パンドラサーガ</a><a href="/blog-entry-597.html">別のゲーム</a><img src="http://blog-imgs-24-origin.fc2.com/pandora.jpg"><script src="https://static.fc2.com/ad.js"></script><img src="https://ads.example.jp/ad.png"></div><div class="ently_outline"><h2 class="ently_title">別のゲーム</h2><img src="http://blog-imgs-24-origin.fc2.com/other.jpg"></div></div></body></html>','html.parser')
        self.assertTrue(relevant(good,u,False))
        v=discovery_view(good,u)
        urls={x for x,_ in slmoon_links(v,u)}
        self.assertEqual(urls,{'https://slmoon.blog21.fc2.com/blog-category-95.html','https://static.fc2.com/style.css','http://blog-imgs-24-origin.fc2.com/pandora.jpg'})
        good.select_one('#center').decompose()
        self.assertFalse(relevant(good,u,True))
    def test_slmoon_audit_independent_version(self):
        state=fresh_state();state['mmofanAuditVersion']=1
        root='https://slmoon.blog21.fc2.com/blog-entry-596.html'
        wrong='http://slmoon.blog21.fc2.com/blog-entry-536.html'
        pending='https://slmoon.blog21.fc2.com/blog-category-62.html'
        state['queue']={'bad':{'scope':SLMOON_SCOPE,'url':wrong,'status':'accepted','format':'html','sha256':'a','retained':True,'provenance':'internal:'+key(root)},
            'old':{'scope':SLMOON_SCOPE,'url':pending,'status':'pending','provenance':'internal:'+key(root)},
            'new':{'scope':SLMOON_SCOPE,'url':pending,'status':'pending','provenance':'registry:other'}}
        d={'version':1,'scope':SLMOON_SCOPE,'retainedSource':root,'reviewedUnrelated':[{'url':wrong,'sha256':'a'}],'retainedDiscoveryUrls':[]}
        self.assertEqual(slmoon_topic_audit(state,d),{'quarantined':1,'removedUnverifiedDiscoveries':1})
        self.assertTrue(state['queue']['bad']['retained'])
        self.assertIn('new',state['queue'])
        self.assertEqual(slmoon_topic_audit(state,d),{'quarantined':0,'removedUnverifiedDiscoveries':0})
        self.assertEqual(state['slmoonAuditVersion'],1)
        self.assertEqual(state['mmofanAuditVersion'],1)
    def test_mmofan_title_not_sidebar_and_main_only(self):
        u='https://mmofan.blog39.fc2.com/blog-entry-3220.html'
        wrong=BeautifulSoup('<html><title>別のゲーム</title><body><aside>パンドラサーガ</aside><div id="box_main"><div class="entry_title">別のゲーム</div></div></body></html>','html.parser')
        self.assertFalse(relevant(wrong,u,True))
        good=BeautifulSoup('<html><head><title>パンドラサーガ MMOfan</title><link rel="stylesheet" href="/style.css"></head><body><aside><a href="/blog-category-999.html">別のゲーム</a></aside><div id="box_main"><div class="entry_title">パンドラサーガ</div><a href="/blog-category-301.html">攻略</a></div></body></html>','html.parser')
        self.assertTrue(relevant(good,u,False))
        v=discovery_view(good,u)
        urls={x for x,_ in links(v,u)}
        self.assertIn('https://mmofan.blog39.fc2.com/blog-category-301.html',urls)
        self.assertIn('https://mmofan.blog39.fc2.com/style.css',urls)
        self.assertNotIn('https://mmofan.blog39.fc2.com/blog-category-999.html',urls)
        good.select_one('#box_main').decompose()
        self.assertFalse(relevant(good,u,True))
    def test_mmofan_migration_preserves_independent_discovery(self):
        root='https://mmofan.blog39.fc2.com/blog-entry-3220.html'
        wrong='http://mmofan.blog39.fc2.com/blog-entry-11527.html'
        keep='https://mmofan.blog39.fc2.com/blog-category-301.html'
        pending='https://mmofan.blog39.fc2.com/blog-category-999.html'
        state=fresh_state()
        def q(url,status,provenance,**extra):
            return {'scope':MMOFAN_SCOPE,'url':url,'status':status,'provenance':provenance,**extra}
        state['queue']={'bad':q(wrong,'accepted','internal:'+key(root),format='html',sha256='a',retained=True),
            'alternate':q(wrong,'accepted','internal:'+key(root),format='html',sha256='b'),
            'root':q(root,'accepted','registry:205',format='html',sha256='c'),
            'keep':q(keep,'pending','internal:'+key(root)),
            'pending':q(pending,'retry','internal:'+key(wrong)),
            'independent':q(pending,'pending','registry:other'),
            'foreign':{**q(pending,'pending','internal:'+key(wrong)),'scope':'example.jp/'}}
        doc={'version':1,'scope':MMOFAN_SCOPE,'retainedSource':root,'reviewedUnrelated':[{'url':wrong,'sha256':'a'}],'retainedDiscoveryUrls':[keep]}
        self.assertEqual(mmofan_topic_audit(state,doc),{'quarantined':1,'removedUnverifiedDiscoveries':1})
        self.assertEqual(state['queue']['bad']['status'],'rejected-topic')
        self.assertTrue(state['queue']['bad']['retained'])
        self.assertEqual(state['queue']['alternate']['status'],'accepted')
        self.assertNotIn('pending',state['queue'])
        self.assertTrue(all(k in state['queue'] for k in ('keep','root','independent','foreign')))
        state['queue']['later']=q(pending,'pending','internal:'+key(root))
        self.assertEqual(mmofan_topic_audit(state,doc),{'quarantined':0,'removedUnverifiedDiscoveries':0})
        self.assertIn('later',state['queue'])
    def test_news_discovery_isolates_pandora_assets(self):
        src='https://www.4gamer.net/games/042/G004203/20090416008/'
        soup=BeautifulSoup('<html><head><link rel="stylesheet" href="/style.css"></head><body><div class="maintxt">パンドラサーガの攻略<img src="/games/042/G004203/20090416008/TN/007.jpg"></div><aside><img src="/games/040/G004099/20090418003/TN/018.gif"></aside></body></html>','html.parser')
        view=discovery_view(soup,src)
        assets={u for u,k in links(view,src)}
        self.assertIn('https://www.4gamer.net/style.css',assets)
        self.assertIn('https://www.4gamer.net/games/042/G004203/20090416008/TN/007.jpg',assets)
        self.assertFalse(any('G004099' in u for u in assets))
        state=fresh_state()
        bad='https://www.4gamer.net/games/040/G004099/20090418003/TN/018.gif'
        self.assertFalse(queue_add(state,bad,'20090419','asset',safe_scope(src),'internal:test'))
        state['queue']['old']={'url':bad,'status':'accepted'}
        self.assertEqual(prune_unrelated_game_assets(state),1)
        self.assertTrue(relevant(soup,src,False))
        unrelated=BeautifulSoup('<body><div class="maintxt">別のゲームです。</div><aside>パンドラサーガ</aside></body>','html.parser')
        self.assertFalse(relevant(unrelated,src,True))
    def test_weekly_report_discovery_isolates_game_table(self):
        src='https://game.watch.impress.co.jp/docs/updateinfo/online/316732.html'
        soup=BeautifulSoup('<html><head><title>オンラインゲーム</title></head><body><table><tr><td><table><tr><td>■ パンドラサーガ <a href="https://pandorasaga.com/news">更新</a><img src="/pandora.jpg"></td></tr></table><table><tr><td>別のゲーム<img src="/other.jpg"></td></tr></table></td></tr></table></body></html>','html.parser')
        view=discovery_view(soup,src);urls={u for u,k in links(view,src)}
        self.assertIn('https://game.watch.impress.co.jp/pandora.jpg',urls)
        self.assertNotIn('https://game.watch.impress.co.jp/other.jpg',urls)
        self.assertTrue(relevant(soup,src,False))
        self.assertIn('other.jpg',str(soup))
    def test_jp_filter(self):
        for lang,text,expected in [('ja','パンドラサーガの戦争攻略を説明します。日本語の文章です。',True),('en','Pandora Saga game guide in English',False),('ko','판도라 사가 게임 가이드 안내',False),('','パンドラサーガの戦争攻略を説明します。日本語の文章です。',True),('','你好，這是一個中文遊戲網站，角色技能與攻略。',False)]:
            s=BeautifulSoup(f'<html lang="{lang}"><body>{text}</body></html>','html.parser')
            self.assertEqual(language(s)[0],expected)
    def test_narrow_shared_scope_and_migration(self):
        clan='http://guild.mmo-station.com/room/4098'
        memoir='https://kakuyomu.jp/works/16817139556104175824/episodes/16817139558796277957'
        category='https://plaza.rakuten.co.jp/seiryuweb/diary/ctgylist/?ctgy=7'
        self.assertEqual(safe_scope(clan),'guild.mmo-station.com/room/4098/')
        self.assertFalse(within('http://guild.mmo-station.com/room/1234',safe_scope(clan)))
        self.assertEqual(safe_scope('http://ash.jp/~tukuyomi/'),'ash.jp/~tukuyomi/')
        self.assertFalse(within('http://ash.jp/~another/',safe_scope('http://ash.jp/~tukuyomi/')))
        self.assertFalse(within(memoir.rsplit('/',1)[0]+'/1234',safe_scope(memoir)))
        self.assertTrue(within(category,safe_scope(category)))
        self.assertFalse(within(category.replace('ctgy=7','ctgy=8'),safe_scope(category)))
        self.assertTrue(within('https://noskill.blog113.fc2.com/?date=200802',safe_scope('https://noskill.blog113.fc2.com/?date=200802')))
        state=fresh_state()
        state['queue']={'old':{'url':clan,'scope':'guild.mmo-station.com/room/','kind':'page','status':'accepted','retained':True},'unrelated':{'url':'http://guild.mmo-station.com/room/','scope':'guild.mmo-station.com/room/','kind':'page','status':'pending'}}
        state['index']={'guild.mmo-station.com/room/':{'complete':False}}
        state['verifiedScopes']=['guild.mmo-station.com/room/']
        self.assertEqual(migrate_scopes(state),{'moved':1,'removed':1,'resetIndexes':1})
        self.assertEqual(len(state['queue']),1)
        self.assertTrue(next(iter(state['queue'].values()))['retained'])
        self.assertEqual(state['verifiedScopes'],['guild.mmo-station.com/room/4098/'])
    def test_legacy_wiki_host_migration_only_anchored_accounts(self):
        root='http://wiki.livedoor.jp/bandaidyu/'
        child=root+'d/guide'
        other='http://wiki.livedoor.jp/unrelated/d/'
        asset='http://image01.wiki.livedoor.jp/b/u/bandaidyu/site.css'
        state=fresh_state()
        state['queue']={'root':{'url':root,'scope':'wiki.livedoor.jp/','kind':'page','status':'accepted','retained':True,'provenance':'registry:272'},
                        'child':{'url':child,'scope':'wiki.livedoor.jp/','kind':'page','status':'pending','provenance':'internal:'+key(root)},
                        'other':{'url':other,'scope':'wiki.livedoor.jp/','kind':'page','status':'pending','provenance':'internal:'+key(root)},
                        'staff':{'url':'http://wiki.livedoor.jp/staff_wiki/d/','scope':'wiki.livedoor.jp/','kind':'page','status':'pending','provenance':'internal:'+key(root)},
                        'edit':{'url':root+'e/add','scope':'wiki.livedoor.jp/','kind':'page','status':'pending','provenance':'internal:'+key(root)},
                        'asset':{'url':asset,'scope':'wiki.livedoor.jp/','kind':'asset','status':'pending','provenance':'internal:'+key(root)}}
        state['index']={'wiki.livedoor.jp/':{'complete':False}}
        state['verifiedScopes']=['wiki.livedoor.jp/']
        summary=migrate_scopes(state)
        self.assertEqual(summary,{'moved':3,'removed':3,'resetIndexes':1})
        self.assertEqual({q['url'] for q in state['queue'].values()},{root,child,asset})
        self.assertEqual({q['scope'] for q in state['queue'].values()},{'wiki.livedoor.jp/bandaidyu/'})
        self.assertEqual(state['verifiedScopes'],['wiki.livedoor.jp/bandaidyu/'])
        self.assertFalse(within(other,safe_scope(root)))
        self.assertFalse(queue_add(state,root+'e/add'))
        self.assertIsNone(safe_scope('http://wiki.livedoor.jp/staff_wiki/'))
    def test_public_guest_board_and_private_guild_board(self):
        guest='http://guild.mmo-station.com/bbs/list/guest/4098'
        private='http://guild.mmo-station.com/bbs/list/guild/4098'
        self.assertEqual(safe_scope(guest),'guild.mmo-station.com/bbs/list/guest/4098/')
        self.assertTrue(within(guest,safe_scope(guest)))
        self.assertFalse(within(guest.replace('4098','1234'),safe_scope(guest)))
        self.assertTrue(known_private(private))
        state=fresh_state()
        self.assertTrue(queue_add(state,guest))
        self.assertFalse(queue_add(state,private))
    def test_availability_exact_capture(self):
        request='https://example.jp/a?id=1'
        def payload(url,stamp='20101128000000'):
            return {'archived_snapshots':{'closest':{'url':url,'timestamp':stamp,'status':'200','available':True}}}
        self.assertEqual(availability_capture(payload('http://web.archive.org/web/20101128000000/http://example.jp/a?id=1'),request),'20101128000000')
        self.assertIsNone(availability_capture(payload('http://web.archive.org/web/20101128000000/http://example.jp/a?id=2'),request))
        self.assertIsNone(availability_capture(payload('http://web.archive.org/web/20101128000000/http://other.jp/a?id=1'),request))
        self.assertIsNone(availability_capture({},request))
        self.assertIsNone(availability_capture(payload('http://web.archive.org/web/20101128000000/http://example.jp/a?id=1','20120101000000'),request))
    def test_confirmed_capture_migration(self):
        q={'status':'retry','stamp':'20101128000000','priority':5,'attempts':2,'provenance':'registry:213'}
        pin_confirmed_capture(q,'20101128000000')
        self.assertEqual(q['provenance'],'user-confirmed-capture')
        self.assertEqual(q['attempts'],2)
        q.update(availabilityChecked=True,availabilityHint='20120101000000',availabilityError='timeout',reason='404')
        pin_confirmed_capture(q,'20101129000000')
        self.assertEqual((q['stamp'],q['status'],q['attempts']),('20101129000000','pending',0))
        for field in ('availabilityChecked','availabilityHint','availabilityError','reason'):
            self.assertNotIn(field,q)
        q.update(status='accepted',retained=True)
        before=dict(q)
        pin_confirmed_capture(q,'20101130000000')
        self.assertEqual(q,before)
    def test_cdx_backoff_preserves_cursor_and_allows_legacy_recovery(self):
        old={'attempts':12,'cursor':'resume-here','rows':1200,'error':'timeout','complete':False}
        self.assertTrue(index_retry_ready(old,100))
        fail=index_failure(old,'timeout',100)
        self.assertEqual(fail['attempts'],13)
        self.assertEqual(fail['consecutiveFailures'],1)
        self.assertEqual((fail['cursor'],fail['rows']),('resume-here',1200))
        self.assertFalse(index_retry_ready(fail,100))
        self.assertTrue(index_retry_ready(fail,86500))
        fail2=index_failure(fail,'timeout',86500)
        self.assertEqual(fail2['retryAfter'],86500+2*86400)
        self.assertFalse(index_retry_ready({'complete':True},10**10))
        for _ in range(10):fail2=index_failure(fail2,'timeout',fail2['retryAfter'])
        self.assertLessEqual(fail2['retryAfter']-fail['retryAfter'],100*86400)
        capped=index_failure({'consecutiveFailures':100},'timeout',0)
        self.assertEqual(capped['retryAfter'],7*86400)
    def test_capture_retry_cooldown_and_legacy_migration(self):
        q={'status':'retry','attempts':3,'stamp':'20101128000000'}
        capture_failure(q,TimeoutError('timed out'),100)
        self.assertEqual(q['status'],'retry')
        self.assertEqual(q['retryAfter'],86500)
        self.assertFalse(capture_retry_ready(q,86499))
        self.assertTrue(capture_retry_ready(q,86500))
        capture_failure(q,ConnectionRefusedError('connection refused'),86500)
        self.assertEqual(q['retryAfter'],86500+2*86400)
        for _ in range(10):
            now=q['retryAfter'];capture_failure(q,TimeoutError('timed out'),now)
            self.assertLessEqual(q['retryAfter']-now,7*86400)
        capture_failure(q,ValueError('HTTP Error 404'),q['retryAfter'])
        self.assertEqual(q['status'],'unresolved')
        self.assertNotIn('retryAfter',q)
        state=fresh_state()
        state['queue']={'network':{'status':'unresolved','reason':'connection reset'},'missing':{'status':'unresolved','reason':'HTTP Error 404'}}
        self.assertEqual(restore_network_retries(state),1)
        self.assertEqual(state['queue']['network']['status'],'retry')
        self.assertEqual(state['queue']['missing']['status'],'unresolved')
        q.update(retryAfter=123,networkFailures=2,availabilityChecked=True)
        reset_capture_date(q,'20101129000000')
        self.assertEqual((q['status'],q['attempts']),('pending',0))
        for field in ('retryAfter','networkFailures','availabilityChecked','reason'):
            self.assertNotIn(field,q)
    def test_visual_reference_priority_never_adds_or_revives(self):
        state=fresh_state()
        official='https://pandorasaga.com/img/main.css'
        other='https://pandorasaga.com/img/other.css'
        def q(url,scope,status='pending',attempts=0):
            return {'url':url,'scope':scope,'status':status,'attempts':attempts,'kind':'asset','priority':8}
        state['queue']={'b':q(official,'pandorasaga.com/'),'a':q(other,'pandorasaga.com/'),'foreign':q(official,'example.jp/'),'done':q(official,'pandorasaga.com/','accepted')}
        rows=[{'url':official,'referenceCount':29},{'url':'https://pandorasaga.com/img/absent.css','referenceCount':20}]
        self.assertEqual(visual_reference_priorities(state,rows),1)
        self.assertEqual(set(state['queue']),{'a','b','foreign','done'})
        self.assertEqual(state['queue']['done']['status'],'accepted')
        self.assertNotIn('visualReferenceCount',state['queue']['done'])
        self.assertNotIn('visualReferenceCount',state['queue']['foreign'])
        self.assertEqual(choose_capture(list(state['queue'].items())[:2],0)[0],'b')
        state['queue']['b']['attempts']=1
        self.assertEqual(choose_capture(list(state['queue'].items())[:2],0)[0],'a')
        self.assertEqual(visual_reference_priorities(state,[]),0)
        self.assertNotIn('visualReferenceCount',state['queue']['b'])
        with self.assertRaises(ValueError):visual_reference_priorities(state,[{'url':'https://example.jp/img/main.css','referenceCount':29}])
    def test_visual_selector_weight_keeps_nonmatches_in_normal_queue(self):
        state=fresh_state();u='https://pandorasaga.com/img/race.jpg'
        q={'url':u,'scope':'pandorasaga.com/','kind':'asset','status':'retry','attempts':2,'retryAfter':987,'priority':12}
        state['queue']={'target':q.copy()}
        for n in (0,1,4):
            self.assertEqual(visual_reference_priorities(state,[{'url':u,'referenceCount':108,'priorityReferenceCount':n}]),0)
            self.assertEqual(state['queue']['target'],q)
            self.assertFalse(high_value_replay(state['queue']['target']))
        self.assertEqual(visual_reference_priorities(state,[{'url':u,'referenceCount':108,'priorityReferenceCount':5}]),1)
        self.assertEqual(state['queue']['target']['visualReferenceCount'],5)
        self.assertEqual(capture_order(('target',state['queue']['target']))[0],19)
        state['privateTargets']=[u]
        self.assertEqual(visual_reference_priorities(state,[{'url':u,'referenceCount':108,'priorityReferenceCount':100}]),0)
        self.assertEqual(state['queue']['target'],q)
        for bad in (-1,109,True,'5'):
            with self.assertRaises(ValueError):visual_reference_priorities(state,[{'url':u,'referenceCount':108,'priorityReferenceCount':bad}])
    def test_fan_visual_priority_exact_scope_and_retry(self):
        state=fresh_state()
        u='https://static.example.jp/style.css'
        def q(scope,status='pending',kind='asset',url=u):
            return {'url':url,'scope':scope,'status':status,'kind':kind,'priority':12,'attempts':1,'retryAfter':987}
        state['queue']={'target':q('fan.example.jp/'),'other':q('other.example.jp/'),'accepted':q('fan.example.jp/','accepted'),'page':q('fan.example.jp/',kind='page')}
        rows=[{'scope':'fan.example.jp/','url':u,'referenceCount':8}]
        self.assertEqual(fan_visual_reference_priorities(state,rows),1)
        self.assertEqual(state['queue']['target']['fanVisualReferenceCount'],8)
        self.assertEqual(state['queue']['target']['retryAfter'],987)
        self.assertEqual(state['queue']['target']['attempts'],1)
        self.assertEqual(len(state['queue']),4)
        self.assertEqual(capture_order(('target',state['queue']['target']))[0],12)
        for k in ('other','accepted','page'):self.assertNotIn('fanVisualReferenceCount',state['queue'][k])
        state['privateTargets']=[u]
        self.assertEqual(fan_visual_reference_priorities(state,rows),0)
        self.assertNotIn('fanVisualReferenceCount',state['queue']['target'])
        for bad in ('https://ecx.images-amazon.com/a.jpg','https://www.4gamer.net/tags/TS/TS001/screenshot.jpg','https://www.4gamer.net/image/button_affiliate_amazon.gif','https://www.4gamer.net/games/042/G009999/screenshot.jpg'):
            with self.assertRaises(ValueError):fan_visual_reference_priorities(state,[{'scope':'fan.example.jp/','url':bad,'referenceCount':2}])
        with self.assertRaises(ValueError):fan_visual_reference_priorities(state,rows+rows)
    def test_head_icon_effective_weight_keeps_normal_queue_and_retry_state(self):
        scope='fan.example.jp/';url='https://cdn.example.jp/site-badge.png'
        q={'url':url,'scope':scope,'status':'retry','kind':'asset','priority':8,'attempts':2,'retryAfter':987,'stamp':'20101128'}
        state=fresh_state();state['queue']={'target':q.copy(),'done':{**q,'status':'accepted'},
                                          'other':{**q,'scope':'other.example.jp/'},'page':{**q,'kind':'page'}}
        row={'scope':scope,'url':url,'referenceCount':12}
        self.assertEqual(fan_visual_reference_priorities(state,[row]),1)
        self.assertEqual(capture_order(('target',state['queue']['target']))[0],12)
        self.assertEqual(fan_visual_reference_priorities(state,[{**row,'priorityReferenceCount':0}]),0)
        self.assertEqual(state['queue']['target'],q)
        self.assertEqual(capture_order(('target',state['queue']['target']))[0],16)
        self.assertFalse(high_value_replay(state['queue']['target']))
        self.assertFalse(capture_retry_ready(state['queue']['target'],986))
        self.assertEqual(len(state['queue']),4)
        for key in ('done','other','page'):self.assertNotIn('fanVisualReferenceCount',state['queue'][key])
        self.assertEqual(fan_visual_reference_priorities(state,[{**row,'priorityReferenceCount':12}]),1)
        state['privateTargets']=[url]
        self.assertEqual(fan_visual_reference_priorities(state,[{**row,'priorityReferenceCount':12}]),0)
        self.assertEqual(state['queue']['target'],q)
        for bad in (-1,1,11,13,True,'0'):
            with self.assertRaises(ValueError):fan_visual_reference_priorities(state,[{**row,'priorityReferenceCount':bad}])

    def test_fan_visual_v2_loader_prioritizes_rendered_resource_without_seeding(self):
        scope='fan.example.jp/';icon='https://cdn.example.jp/site-badge.png';css='https://cdn.example.jp/layout.css'
        doc={'version':2,'rows':[{'scope':scope,'url':icon,'referenceCount':12,'priorityReferenceCount':0},
                                {'scope':scope,'url':css,'referenceCount':2,'priorityReferenceCount':2}]}
        original_read=Path.read_text
        def read_text(path,*a,**kw):
            if path==ROOT/'data/fan-visual-priorities.json':return json.dumps(doc)
            return original_read(path,*a,**kw)
        class Fake:
            requests=0
            def __init__(self):self.urls=[]
            def get(self,url):
                self.requests+=1;self.urls.append(snapshot_parts(url)[1]);raise StopImport('HTTP 503; stopped safely')
            def index(self,params):
                self.requests+=1;raise AssertionError('unexpected CDX request')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);args=SimpleNamespace(state=root/'state.json',report=root/'report.json',output=root/'raw',package=root/'package.zip',mode='custom',url='https://'+scope,retain=False,budget=10,index_pages=1,index_limit=10)
            state=fresh_state();seed_mode(state,args.mode,args.url)
            for q in state['queue'].values():q.update(status='accepted',retained=True)
            for url in (icon,css):queue_add(state,url,'20101128','asset',scope,'internal:fixture',8)
            state['verifiedScopes']=[scope];state['index'][scope]={'complete':True};before=set(state['queue']);save(args.state,state)
            fetch=Fake()
            with patch.object(Path,'read_text',read_text):result=run(args,fetch)
            self.assertEqual(fetch.urls,[css]);self.assertEqual(result['requests'],1)
            self.assertEqual(result['priorityReplayBeforeIndex'],1);self.assertEqual(result['fanVisualPrioritized'],1)
            saved=json.loads(args.state.read_text());self.assertEqual(set(saved['queue']),before)
            icon_q=next(q for q in saved['queue'].values() if q['url']==icon)
            self.assertEqual(icon_q['status'],'pending');self.assertEqual(icon_q['attempts'],0)
            self.assertNotIn('fanVisualReferenceCount',icon_q)
    def test_navigation_priorities_only_existing_public_pages(self):
        state=fresh_state()
        official='https://pandorasaga.com/index.action'
        private='https://pandorasaga.com/support/hidden.html'
        def q(url,scope='pandorasaga.com/',status='pending',kind='page'):
            return {'url':url,'scope':scope,'status':status,'kind':kind,'priority':15,'attempts':0}
        state['queue']={'b':q(official),'a':q('https://pandorasaga.com/other.html'),'done':q(official,status='accepted'),'foreign':q(official,scope='other.jp/'),'private':q(private),'asset':q(official,kind='asset')}
        state['privateTargets']=[private]
        rows=[{'url':official,'referenceCount':48},{'url':private,'referenceCount':10},{'url':'https://pandorasaga.com/absent.html','referenceCount':10}]
        self.assertEqual(navigation_reference_priorities(state,rows),1)
        self.assertEqual(len(state['queue']),6)
        self.assertEqual(choose_capture(list(state['queue'].items())[:2],0)[0],'b')
        self.assertEqual(choose_capture(list(state['queue'].items())[:2],0,roots=True)[0],'a')
        state['queue']['b']['attempts']=1
        self.assertEqual(choose_capture(list(state['queue'].items())[:2],0)[0],'a')
        for k in ('done','foreign','private','asset'):self.assertNotIn('navigationReferenceCount',state['queue'][k])
        with self.assertRaises(ValueError):navigation_reference_priorities(state,[{'url':'https://pandorasaga.com/login','referenceCount':10}])
        self.assertEqual(navigation_reference_priorities(state,[]),0)
        self.assertNotIn('navigationReferenceCount',state['queue']['b'])
    def test_page_scope_slots_preserve_assets_and_roots(self):
        def item(name,kind,scope,priority):
            return name,{'url':'https://example.jp/'+name,'kind':kind,'scope':scope,'priority':priority,'attempts':0}
        official=item('official.html','page','pandorasaga.com/',15)
        fan=item('fan.html','page','example.jp/',1)
        css=item('style.css','asset','pandorasaga.com/',8)
        image=item('image.png','asset','example.jp/',8)
        items=[official,fan,css,image]
        self.assertEqual([choose_capture(items,i)[0] for i in range(6)],['official.html','fan.html','style.css','official.html','fan.html','image.png'])
        self.assertEqual([choose_capture(items[:2],i)[0] for i in range(4)],['official.html','fan.html','official.html','fan.html'])
        self.assertEqual(choose_capture([official,css],1)[0],'official.html')
        self.assertEqual(choose_capture([fan,image],0)[0],'fan.html')
        self.assertEqual(choose_capture(items,0,roots=True)[0],'fan.html')
    def test_visual_asset_slots(self):
        def item(name,kind,priority=8):
            return name,{'url':'https://example.jp/'+name,'kind':kind,'priority':priority,'attempts':0}
        page=item('guide.html','page',15)
        css=item('style.css?v=1','asset',8)
        image=item('image.PNG','asset',8)
        script=item('script.js','asset',1)
        items=[page,css,image,script]
        self.assertEqual([choose_capture(items,i)[0] for i in range(6)],['guide.html','guide.html','style.css?v=1','guide.html','guide.html','image.PNG'])
        self.assertEqual([choose_capture(items[1:],i)[0] for i in range(4)],['style.css?v=1','image.PNG','style.css?v=1','image.PNG'])
        self.assertEqual(choose_capture([page,image,script],2)[0],'image.PNG')
        self.assertEqual(choose_capture([page,css,script],5)[0],'style.css?v=1')
        self.assertEqual(choose_capture([script],0)[0],'script.js')
        self.assertEqual(visual_asset_lane({'url':'https://example.jp/font.woff2'}),'layout')
        self.assertEqual(visual_asset_lane({'url':'https://example.jp/old.svg'}),'inert-or-unknown')
    def test_capture_scheduler_balances_lanes(self):
        pending=[('a',{'kind':'asset','priority':8,'attempts':0}),('p',{'kind':'page','priority':15,'attempts':0}),('r',{'kind':'page','priority':1,'attempts':2})]
        self.assertEqual([choose_capture(pending,i)[1]['kind'] for i in range(6)],['page','page','asset','page','page','asset'])
        self.assertEqual(choose_capture(pending[:1],0)[0],'a')
        self.assertEqual(choose_capture(pending[1:],2)[0],'r')
        self.assertEqual(choose_capture(pending,0,roots=True)[0],'a')
    def test_wall_clock_budget(self):
        f=CloudFetcher(2.5,12,1000,45,wall_seconds=1)
        with self.assertRaises(StopImport):f.check_budget()
        self.assertEqual(f.requests,0)
    def test_index_cursor(self):
        rows,cursor=index_parse(b'20101128000000 http://example.jp/a text/html 200\n\nabcdef\n')
        self.assertEqual(rows,[('20101128000000','http://example.jp/a','text/html')]);self.assertEqual(cursor,'abcdef')
        self.assertRaises(ValueError,index_parse,b'<html>error</html>')
    def test_scope_and_queue(self):
        state=fresh_state()
        self.assertFalse(queue_add(state,'https://wikiwiki.jp/pandoras/'))
        self.assertTrue(queue_add(state,'https://atwiki.jp/wiki/pandora/'))
        self.assertFalse(queue_add(state,'https://wikiwiki.jp/pandoras/'))
        self.assertFalse(within('https://wikiwiki.jp/other/','wikiwiki.jp/pandoras/'))
        self.assertFalse(within('https://wikiwiki.jp/common/assets/skin.css','wikiwiki.jp/pandoras/','asset'))
        self.assertFalse(within('https://wikiwiki.jp/common/assets/skin.css','wikiwiki.jp/pandoras/','page'))
        self.assertEqual(safe_scope('https://kako.5ch.io/test/read.cgi/net/1321364782'),'kako.5ch.io/test/read.cgi/net/1321364782/')
        self.assertFalse(within('https://kako.5ch.io/test/read.cgi/net/999','kako.5ch.io/test/read.cgi/net/1321364782/'))
    def test_exclusion_migrates_existing_state_and_blocks_reentry(self):
        state=fresh_state()
        state['queue']={'old':{'url':'https://wikiwiki.jp/pandoras/','scope':'wikiwiki.jp/pandoras/','status':'accepted'},'cdn':{'url':'https://cdn.example.net/x.png','scope':'wikiwiki.jp/pandoras/','status':'pending'},'foreign':{'url':'https://sub.wikiwiki.jp/x.png','scope':'example.jp/','status':'pending'},'keep':{'url':'https://atwiki.jp/wiki/pandora/','scope':'atwiki.jp/wiki/pandora/','status':'pending'}}
        state['index']={'wikiwiki.jp/pandoras/':{'complete':True},'atwiki.jp/wiki/pandora/':{'complete':False}}
        state['verifiedScopes']=['wikiwiki.jp/pandoras/','atwiki.jp/wiki/pandora/']
        self.assertEqual(prune_excluded(state),{'queue':3,'indexes':1})
        self.assertEqual(list(state['queue']),['keep'])
        self.assertEqual(state['verifiedScopes'],['atwiki.jp/wiki/pandora/'])
        self.assertFalse(queue_add(state,'https://wikiwiki.jp/common/assets/x.css','20101128','asset','example.jp/','internal:test'))
        self.assertFalse(queue_add(state,'https://web.archive.org/web/20101128000000/https://wikiwiki.jp/pandoras/'))
        self.assertIsNone(safe_scope('https://www.wikiwiki.jp./pandoras/'))
        self.assertIsNotNone(safe_scope('https://seesaawiki.jp/w/pandora/'))
        self.assertIsNotNone(safe_scope('https://gamerch.com/pandora/'))
        with self.assertRaises(ValueError):seed_mode(state,'custom','wikiwiki.jp/pandoras/')
        seed_mode(state,'all_jp_sources')
        self.assertFalse(any(excluded_source(q['url']) for q in state['queue'].values()))
    def test_discovery_new_sources_and_redirect(self):
        from fetch_wayback_site import ArchiveRedirect
        from urllib.request import Request
        with self.assertRaises(ValueError):
            ArchiveRedirect().redirect_request(Request('https://web.archive.org/web/2010/http://test.jp'),None,302,'',{},'https://web.archive.org/web/2010/http://wikiwiki.jp/pandoras/')
        u='https://www.mmoinfo.net/ranking/votec.cgi?item=6886&kako=2011&no=1'
        sc=safe_scope(u)
        self.assertTrue(within(u,sc))
        self.assertFalse(within('https://www.mmoinfo.net/ranking/votec.cgi?item=99',sc))
        self.assertTrue(within('https://www.onlinegamer.jp/game/1000000347/',safe_scope('https://www.onlinegamer.jp/game/1000000347/')))
        self.assertFalse(within('https://www.onlinegamer.jp/game/1000000347/other',safe_scope('https://www.onlinegamer.jp/game/1000000347/')))
        state=fresh_state();seed_mode(state,'discover_new_jp_sites')
        self.assertTrue(any('dainsleif.nobody.jp' in q['url'] for q in state['queue'].values()))
        self.assertTrue(any('seesaawiki.jp/w/caster5mg2007/' in q['url'] for q in state['queue'].values()))
    def test_member_only_board_not_discovered(self):
        state=fresh_state()
        state['queue']={'private':{'url':'http://iktusn0124.bbs.fc2.com/','scope':'iktusn0124.bbs.fc2.com/','status':'pending'}}
        self.assertEqual(prune_private(state),1)
        self.assertFalse(queue_add(state,'http://iktusn0124.bbs.fc2.com/'))
        self.assertTrue(queue_add(state,'http://iktusn.bbs.fc2.com/'))
        self.assertFalse(queue_add(state,'http://ash.jp/~tukuyomi/cgi-bin/gate/gate.cgi'))
        soup=BeautifulSoup('<a href="https://secret.example/bbs"><img alt="メンバー掲示板"></a><a href="https://open.example/bbs">一般掲示板</a><a href="https://clan.example/"><img alt="クランバナー"></a>','html.parser')
        state['privateTargets']=list(private_targets(soup,'https://test.jp/'))
        self.assertEqual(state['privateTargets'],['https://secret.example/bbs'])
        self.assertNotIn('https://secret.example/bbs',list(candidates(soup,'https://test.jp/')))
        self.assertIn('https://open.example/bbs',list(candidates(soup,'https://test.jp/')))
        self.assertIn('https://clan.example/',list(candidates(soup,'https://test.jp/')))
        self.assertFalse(queue_add(state,'https://secret.example/bbs'))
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
    def test_service_cooldown_headers_and_migration(self):
        state=fresh_state()
        self.assertFalse(record_service_stop(state,'request budget reached',100))
        self.assertTrue(record_service_stop(state,'CDX HTTP 503; stopped safely',100))
        self.assertEqual(state['serviceRetryAfter'],3700)
        self.assertIsNotNone(active_service_cooldown(state,3699))
        self.assertIsNone(active_service_cooldown(state,3700))
        self.assertTrue(record_service_stop(state,'HTTP 429; stopped, retry later; Retry-After=172800',200))
        self.assertEqual(state['serviceRetryAfter'],173000)
        self.assertTrue(record_service_stop(state,'CDX HTTP 503; stopped safely',300))
        self.assertEqual(state['serviceRetryAfter'],173000)
        self.assertFalse(migrate_service_stop(state,{'stop':'CDX HTTP 503; stopped safely'},400))
        legacy=fresh_state()
        self.assertTrue(migrate_service_stop(legacy,{'stop':'CDX HTTP 503; stopped safely'},100))
        self.assertEqual(legacy['serviceRetryAfter'],3700)
        self.assertFalse(migrate_service_stop(legacy,{'stop':'CDX HTTP 503; stopped safely'},200))
        self.assertEqual(legacy['serviceRetryAfter'],3700)
        date=fresh_state()
        self.assertTrue(record_service_stop(date,'HTTP 503; stopped, retry later; Retry-After=Thu, 01 Jan 1970 03:00:00 GMT',100))
        self.assertEqual(date['serviceRetryAfter'],10800)
    def test_service_cooldown_resumes_without_network(self):
        class Blocked:
            requests=0
            def get(self,url):
                self.requests+=1
                raise StopImport('HTTP 503; stopped, retry later; Retry-After=not specified')
            def index(self,params):raise AssertionError('CDX after stop')
        class NoNetwork:
            requests=0
            def get(self,url):raise AssertionError('replay during cooldown')
            def index(self,params):raise AssertionError('CDX during cooldown')
            def availability(self,url,stamp):raise AssertionError('availability during cooldown')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);args=SimpleNamespace(state=root/'state.json',report=root/'report.json',output=root/'raw',package=root/'package.zip',mode='custom',url='https://test.jp/',retain=False,budget=9,index_pages=1,index_limit=10)
            first=run(args,Blocked())
            self.assertEqual(first['requests'],1)
            self.assertTrue(first['serviceCooldownActive'])
            before=json.loads(args.state.read_text())
            self.assertEqual(sum(q['attempts'] for q in before['queue'].values()),0)
            second=run(args,NoNetwork())
            self.assertEqual(second['requests'],0)
            self.assertEqual(second['serviceRetryAfter'],first['serviceRetryAfter'])
            self.assertEqual(second['statusCounts'],first['statusCounts'])
            self.assertTrue(second['serviceCooldownActive'])
            self.assertFalse(args.package.exists())
    def test_priority_v2_replay_before_index_respects_stop_and_budget(self):
        self.assertEqual(priority_replay_limit(45,12),9)
        self.assertEqual(priority_replay_limit(5,4),0)
        self.assertEqual(priority_replay_limit(150,0),9)
        self.assertEqual(priority_replay_limit(1,0),0)
        class BlockedPriority:
            requests=0
            seen=[]
            def get(self,url):
                self.requests+=1
                _,u=snapshot_parts(url);self.seen.append(u)
                raise StopImport('HTTP 503; stopped safely')
            def index(self,params):raise AssertionError('CDX after stop')
            def availability(self,url,stamp):raise AssertionError('unexpected availability request')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);args=SimpleNamespace(state=root/'state.json',report=root/'report.json',output=root/'raw',package=root/'package.zip',mode='custom',url='http://pandorasaga.com/',retain=False,budget=10,index_pages=1,index_limit=10)
            state=fresh_state();seed_mode(state,args.mode,args.url)
            for q in state['queue'].values():q.update(status='accepted',retained=True)
            state['verifiedScopes']=['pandorasaga.com/']
            doc=json.loads((ROOT/'data/official-visual-priorities.json').read_text(encoding='utf-8'))
            self.assertEqual(doc['version'],2)
            u=doc['rows'][0]['url']
            self.assertTrue(queue_add(state,u,'20101128','asset','pandorasaga.com/','internal:fixture',8))
            save(args.state,state)
            fetch=BlockedPriority();summary=run(args,fetch)
            self.assertEqual(fetch.seen,[u]);self.assertEqual(summary['requests'],1)
            self.assertEqual(summary['priorityReplayBeforeIndex'],1)
            self.assertTrue(summary['serviceCooldownActive'])
            saved=json.loads(args.state.read_text(encoding='utf-8'))
            self.assertEqual(next(q['visualReferenceCount'] for q in saved['queue'].values() if q['url']==u),doc['rows'][0]['priorityReferenceCount'])
            second=run(args,fetch)
            self.assertEqual(fetch.seen,[u]);self.assertEqual(second['priorityReplayBeforeIndex'],0)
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
