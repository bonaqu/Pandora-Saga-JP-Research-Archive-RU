"""Official-first scheduling, version preservation and bounded discovery regressions."""
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import cloud_wayback as cloud
from retain_private_wayback import mark_retained
from cloud_progress import snapshot

URL='https://pandorasaga.com/index.action'
OLD='20131029123456'
LATEST='20200220004206'
NOW=1796500000
GAME_HTML='<html lang="ja"><title>パンドラサーガ</title><body>パンドラサーガの戦争攻略を説明します。日本語の文章です。{links}</body></html>'

class FakeArchive:
    def __init__(self,hint=LATEST,pages=None,rows=None):
        self.requests=0;self.events=[];self.hint=hint;self.pages=pages or {};self.rows=rows or []
    def availability(self,url,stamp):
        self.requests+=1;self.events.append(('availability',url,stamp));return self.hint
    def get(self,replay):
        self.requests+=1;stamp,url=cloud.snapshot_parts(replay);self.events.append(('replay',url,stamp))
        body,mime=self.pages.get((url,stamp),(GAME_HTML.format(links='').encode(),'text/html'))
        return body,mime,'utf-8',replay,stamp,url
    def index(self,params):
        self.requests+=1;self.events.append(('CDX',dict(params)));return self.rows,None

class OfficialPolicyTests(unittest.TestCase):
    def fixture(self,directory):
        root=Path(directory)
        args=SimpleNamespace(state=root/'state.json',report=root/'report.json',output=root/'raw',package=root/'package.zip',mode='custom',url=URL,retain=False,budget=12,index_pages=1,index_limit=20)
        state=cloud.fresh_state();cloud.queue_add(state,URL,OLD,priority=0)
        ident=cloud.key(cloud.OFFICIAL_SCOPE+'|'+URL)
        state['queue'][ident].update(status='accepted',capture=OLD,retained=True,format='html',sha256='a'*64,bytes=100)
        state['verifiedScopes']=[cloud.OFFICIAL_SCOPE];state['index'][cloud.OFFICIAL_SCOPE]={'complete':True}
        cloud.save(args.state,state)
        return args,state,ident
    def run_quiet(self,args,fetch,now=NOW):
        with contextlib.redirect_stdout(io.StringIO()),patch.object(cloud.time,'time',return_value=now):
            return cloud.run(args,fetch)
    def saved(self,args):return json.loads(args.state.read_text())

    def test_explicit_other_site_modes_fail_before_state_or_network(self):
        for mode,url in [(m,None) for m in sorted(cloud.PAUSED_MODES)]+[
                ('custom','https://fan.example.jp/'),('custom','https://pandorasaga.com.evil.example/'),
                ('custom','https://pandorasaga.com@evil.example/'),('custom','https://evil.example/pandorasaga.com/')]:
            with self.subTest(mode=mode,url=url),tempfile.TemporaryDirectory() as d:
                args,_,_=self.fixture(d);args.mode=mode;args.url=url
                before=args.state.read_bytes();fetch=FakeArchive()
                with self.assertRaisesRegex(ValueError,'official'):self.run_quiet(args,fetch)
                self.assertEqual(fetch.requests,0);self.assertEqual(args.state.read_bytes(),before)
                self.assertFalse(args.report.exists());self.assertFalse(args.output.exists())
        self.assertEqual(cloud.official_phase_mode('all_jp_sources'),'official_portal')
        self.assertEqual(cloud.official_phase_mode('bootstrap'),'official_portal')

    def test_deferred_fan_records_and_cursors_survive_retention_and_migrations(self):
        with tempfile.TemporaryDirectory() as d:
            args,state,ident=self.fixture(d);args.mode='all_jp_sources';args.url=None;args.retain=True
            # These historic records would be pruned, migrated or reset by normal maintenance.
            fan_rows=[('wikiwiki.jp/old/','https://wikiwiki.jp/old/','accepted'),
                      ('ash.jp/','https://ash.jp/~guild/index.html','retry'),
                      ('iktusn0124.bbs.fc2.com/','https://iktusn0124.bbs.fc2.com/','accepted')]
            for i,(scope,url,status) in enumerate(fan_rows):
                state['queue']['deferred-'+str(i)]={'scope':scope,'url':url,'kind':'page','stamp':OLD,'status':status,'attempts':3,'priority':0,'retained':False,'reason':'connection timed out','fanNavigationReferenceCount':20}
                state['index'][scope]={'cursor':'unchanged-'+str(i),'attempts':9,'retryAfter':NOW-1,'complete':False}
                state['verifiedScopes'].append(scope)
            before=copy.deepcopy(state);cloud.save(args.state,state)
            class Stop(FakeArchive):
                def get(self,replay):
                    self.requests+=1;self.events.append(('replay',cloud.snapshot_parts(replay)[1]));raise cloud.StopImport('HTTP 503; stopped safely')
            fetch=Stop();result=self.run_quiet(args,fetch);saved=self.saved(args)
            self.assertEqual(result['mode'],'official_portal');self.assertEqual(result['deferredQueueEntries'],3)
            self.assertEqual(fetch.requests,1);self.assertTrue(all(cloud.official_url(e[1]) for e in fetch.events))
            for i,(scope,_,_) in enumerate(fan_rows):
                self.assertEqual(saved['queue']['deferred-'+str(i)],before['queue']['deferred-'+str(i)])
                self.assertEqual(saved['index'][scope],before['index'][scope])
            self.assertEqual([x for x in saved['verifiedScopes'] if x!=cloud.OFFICIAL_SCOPE],[x for x in before['verifiedScopes'] if x!=cloud.OFFICIAL_SCOPE])
            self.assertNotIn('slmoonTopicAuditVersion',saved)

    def test_latest_capture_and_verified_css_chain_keep_old_snapshot(self):
        css='https://cdn.example.jp/theme.css';font='https://cdn.example.jp/theme.woff'
        links='<link rel="stylesheet" href="'+css+'"><a href="https://fan.example.jp/">パンドラサーガ攻略</a>'
        pages={(URL,LATEST):(GAME_HTML.format(links=links).encode(),'text/html'),
               (css,LATEST):(('@font-face{src:url('+font+')}').encode(),'text/css'),
               (font,LATEST):(b'wOFFfixture','font/woff')}
        with tempfile.TemporaryDirectory() as d:
            args,state,ident=self.fixture(d)
            state['privateTargets']=['https://z.example.jp/private','https://a.example.jp/private'];cloud.save(args.state,state)
            fetch=FakeArchive(pages=pages);result=self.run_quiet(args,fetch);saved=self.saved(args)
            self.assertEqual(saved['queue'][ident],state['queue'][ident])
            self.assertEqual(saved['privateTargets'],state['privateTargets'])
            self.assertEqual(result['latestOfficialCandidates'],1)
            self.assertEqual(result['requests'],4)
            self.assertEqual(fetch.events[0],('availability',URL,cloud.LAST_YEAR+'1231235959'))
            self.assertEqual({e[1] for e in fetch.events if e[0]=='replay'},{URL,css,font})
            self.assertEqual(sorted(q['capture'] for q in saved['queue'].values() if q['url']==URL and q['status']=='accepted'),[OLD,LATEST])
            self.assertFalse(any('fan.example.jp' in q['url'] for q in saved['queue'].values()))
            self.assertTrue(args.package.is_file())
            again=FakeArchive();self.run_quiet(args,again,NOW+3600);self.assertEqual(again.requests,0)

    def test_external_asset_requires_accepted_hash_bound_official_provenance(self):
        state=cloud.fresh_state();cloud.queue_add(state,URL,OLD)
        parent=next(iter(state['queue'].values()));parent.update(status='accepted',format='html',sha256='a'*64)
        asset={'scope':cloud.OFFICIAL_SCOPE,'url':'https://cdn.example.jp/a.css','kind':'asset','externalAsset':True,'provenance':'internal:'+cloud.key(URL)}
        self.assertTrue(cloud.official_dependency_allowed(asset,cloud.official_parents(state)))
        for change in ({'provenance':'internal:fixture'},{'kind':'page'},{'scope':'fan.example.jp/'},{'externalAsset':False},{'provenance':'css:'+cloud.key(URL)}):
            with self.subTest(change=change):self.assertFalse(cloud.official_dependency_allowed({**asset,**change},cloud.official_parents(state)))
        for change in ({'status':'pending'},{'sha256':''},{'scope':'fan.example.jp/'}):
            bad=copy.deepcopy(state);next(iter(bad['queue'].values())).update(change)
            with self.subTest(parent=change):self.assertFalse(cloud.official_dependency_allowed(asset,cloud.official_parents(bad)))

    def test_newest_parking_rejection_advances_to_earlier_exact_captures(self):
        parked='20260101000000';redirect='20210411000000'
        parking='<html lang="ja"><body>このドメインは販売されています。お問い合わせはこちらからお願いします。</body></html>'.encode()
        js_redirect=b'<html><script>location.href="https://www42.pandorasaga.com/"</script></html>'
        rows=[(LATEST,'http://pandorasaga.com:80/index.action','text/html'),
              (redirect,URL,'text/html'),('20251201000000','https://www42.pandorasaga.com/index.action','text/html'),
              ('20251202000000','https://pandorasaga.com/wrong-page','text/html')]
        pages={(URL,parked):(parking,'text/html'),(URL,redirect):(js_redirect,'text/html')}
        with tempfile.TemporaryDirectory() as d:
            args,state,ident=self.fixture(d);first=FakeArchive(parked,pages,rows);self.run_quiet(args,first)
            saved=self.saved(args);rejected=next(q for q in saved['queue'].values() if q['stamp']==parked)
            self.assertEqual(rejected['status'],'rejected-topic');self.assertEqual(rejected['rejectedSha256'],cloud.digest(parking))
            self.assertEqual(saved['queue'][ident],state['queue'][ident])
            second=FakeArchive(parked,pages,rows);self.run_quiet(args,second,NOW+86401)
            self.assertEqual(second.requests,2);self.assertEqual(second.events[0][0],'CDX')
            self.assertEqual(second.events[0][1]['matchType'],'exact');self.assertNotIn('collapse',second.events[0][1])
            self.assertEqual([e[2] for e in second.events if e[0]=='replay'],[redirect])
            third=FakeArchive(parked,pages,rows);self.run_quiet(args,third,NOW+2*86401);saved=self.saved(args)
            self.assertEqual([e[2] for e in third.events if e[0]=='replay'],[LATEST])
            self.assertEqual(saved['queue'][ident],state['queue'][ident])
            self.assertEqual(max(q.get('capture','') for q in saved['queue'].values() if q['status']=='accepted'),LATEST)
            self.assertFalse(any(q['stamp'].startswith('202512') for q in saved['queue'].values()))

    def test_exact_capture_redirect_never_marks_new_hint_accepted(self):
        class WrongDate(FakeArchive):
            def get(self,replay):
                raw,mime,charset,final,stamp,url=super().get(replay)
                return raw,mime,charset,final,OLD,url
        with tempfile.TemporaryDirectory() as d:
            args,state,ident=self.fixture(d);result=self.run_quiet(args,WrongDate());saved=self.saved(args)
            self.assertEqual(saved['queue'][ident],state['queue'][ident]);self.assertEqual(result['acceptedThisRun'],{})
            newer=next(q for q in saved['queue'].values() if q['stamp']==LATEST)
            self.assertNotEqual(newer['status'],'accepted');self.assertIn('exact capture',newer['reason'])
            self.assertFalse(args.package.exists())

    def test_latest_probe_service_stop_persists_global_cooldown(self):
        class Blocked(FakeArchive):
            def availability(self,url,stamp):
                self.requests+=1;raise cloud.StopImport('Availability HTTP 503; stopped safely')
        with tempfile.TemporaryDirectory() as d:
            args,_,_=self.fixture(d);result=self.run_quiet(args,Blocked())
            self.assertEqual(result['requests'],1);self.assertTrue(result['serviceCooldownActive'])
            again=FakeArchive();second=self.run_quiet(args,again,NOW+1)
            self.assertEqual(again.requests,0);self.assertEqual(second['serviceRetryAfter'],result['serviceRetryAfter'])

    def test_probe_limits_and_exact_index_cursor_resume(self):
        for budget,used,expected in [(45,0,6),(45,42,2),(4,0,1),(3,0,0),(150,0,6),(1,0,0),(12,12,0)]:
            self.assertEqual(cloud.latest_official_limit(budget,used),expected)
        state=cloud.fresh_state();cloud.queue_official_capture(state,URL,'20260101000000')
        next(iter(state['queue'].values()))['status']='rejected-topic'
        class Paged(FakeArchive):
            def index(self,params):
                self.requests+=1;self.events.append(dict(params));return [],'next'
        first=Paged();checkpoint,added=cloud.probe_latest_official(state,URL,{},first,20,NOW)
        self.assertEqual(first.requests,1);self.assertEqual(added,0);self.assertEqual(checkpoint['cursor'],'next');self.assertFalse(checkpoint['complete'])
        class Complete(FakeArchive):
            def index(self,params):
                self.requests+=1;self.events.append(dict(params));return [],None
        second=Complete();done,_=cloud.probe_latest_official(state,URL,checkpoint,second,20,NOW+86401)
        self.assertEqual(second.events[0]['resumeKey'],'next');self.assertTrue(done['complete'])
        with self.assertRaisesRegex(ValueError,'cursor did not advance'):
            cloud.probe_latest_official(state,URL,checkpoint,Paged(),20,NOW+86401)

    def test_old_cdx_row_never_downgrades_newer_retry(self):
        with tempfile.TemporaryDirectory() as d:
            args,state,ident=self.fixture(d)
            state['queue'][ident].update(status='retry',stamp=LATEST,attempts=2,retryAfter=NOW+86400,reason='connection timed out')
            state['index'][cloud.OFFICIAL_SCOPE]={'complete':False}
            state['officialLatestChecks']={URL:{'retryAfter':NOW+86400}}
            cloud.save(args.state,state);fetch=FakeArchive(rows=[(OLD,URL,'text/html')]);self.run_quiet(args,fetch)
            self.assertEqual(self.saved(args)['queue'][ident],state['queue'][ident])
            self.assertEqual(fetch.requests,1);self.assertEqual(fetch.events[0][0],'CDX')

    def test_retention_marks_only_current_official_capture(self):
        with tempfile.TemporaryDirectory() as d:
            args,state,ident=self.fixture(d)
            state['queue'][ident]['retainedRun']='old-run'
            state['queue']['newer']={**state['queue'][ident],'stamp':LATEST,'capture':LATEST,'retained':False}
            state['queue']['shared-fan']={**state['queue']['newer'],'scope':'fan.example.jp/','retainedRun':'fan-run'}
            before=copy.deepcopy(state);cloud.save(args.state,state)
            cloud.save(args.report,{'activeScopePolicy':'official-site-first','captures':[{'url':URL,'sha256':'a'*64,'capture':LATEST}]})
            mark_retained(args.state,args.report,'new-run');saved=self.saved(args)
            self.assertEqual(saved['queue'][ident],before['queue'][ident])
            self.assertEqual(saved['queue']['shared-fan'],before['queue']['shared-fan'])
            self.assertTrue(saved['queue']['newer']['retained']);self.assertEqual(saved['queue']['newer']['retainedRun'],'new-run')

    def test_progress_separates_deferred_records_and_duplicate_capture_urls(self):
        with tempfile.TemporaryDirectory() as d:
            args,state,ident=self.fixture(d)
            state['queue']['newer']={**state['queue'][ident],'stamp':LATEST,'capture':LATEST}
            state['queue']['fan']={**state['queue'][ident],'scope':'fan.example.jp/','url':'https://fan.example.jp/'}
            cloud.save(args.state,state)
            status=snapshot(Path(d),{}, {'groups':[],'asOf':'2026-12-06'})['cloud']
            self.assertEqual(status['officialQueueEntries'],2);self.assertEqual(status['deferredQueueEntries'],1)
            self.assertEqual(status['acceptedFormats']['html'],3);self.assertEqual(status['acceptedUniqueUrls'],2)
            self.assertEqual(status['queue'],3)


class ReviewedLateOfficialLinksTests(unittest.TestCase):
    def fixture(self):
        return {'version':1,'status':'source-linked-targets-not-confirmed-captures',
                'sourceReportSha256':'a'*64,'officialRawPagesChecked':373,
                'rows':[{'url':'http://pandorasaga.com/game_data/game_data_1_03_01.html',
                         'referenceCount':32,'lateReferenceCount':32,
                         'latestReferringCapture':'20200223032839'}]}

    def test_seed_only_missing_exact_public_pages(self):
        state=cloud.fresh_state();doc=self.fixture();url=doc['rows'][0]['url']
        self.assertEqual(cloud.seed_late_official_links(state,doc),1)
        ident=cloud.key(cloud.OFFICIAL_SCOPE+'|'+url);q=state['queue'][ident]
        self.assertEqual(q['stamp'],'20200223032839')
        self.assertEqual(q['status'],'pending')
        self.assertNotIn('capture',q)
        q.update(status='retry',attempts=4,retryAfter=NOW+3600)
        before=copy.deepcopy(state)
        self.assertEqual(cloud.seed_late_official_links(state,doc),0)
        self.assertEqual(state,before)
        q.update(status='accepted',capture='20130501123456')
        before=copy.deepcopy(state)
        self.assertEqual(cloud.seed_late_official_links(state,doc),0)
        self.assertEqual(state,before)

    def test_no_private_or_unknown_routes(self):
        for suffix in ('/mypage/private.html','/game_data/../account.html','/game_data/x.html?token=abc',
                       '/game_data/x.html#part','/sp/unknown/index.html','/game_data/%2e%2e.html'):
            with self.subTest(suffix=suffix):
                doc=self.fixture();doc['rows'][0]['url']='https://pandorasaga.com'+suffix
                state=cloud.fresh_state()
                with self.assertRaises(ValueError):cloud.seed_late_official_links(state,doc)
                self.assertEqual(state['queue'],{})
        for change in ({'url':'https://evil.example/game_data/x.html'},
                       {'url':'https://pandorasaga.com.evil.example/game_data/x.html'},
                       {'latestReferringCapture':'20260223032839'},
                       {'latestReferringCapture':'20200231032839'},
                       {'lateReferenceCount':33},{'referenceCount':True}):
            with self.subTest(change=change):
                doc=self.fixture();doc['rows'][0].update(change)
                with self.assertRaises(ValueError):cloud.seed_late_official_links(cloud.fresh_state(),doc)
        doc=self.fixture();state=cloud.fresh_state();state['privateTargets']=[doc['rows'][0]['url']]
        self.assertEqual(cloud.seed_late_official_links(state,doc),0)
        self.assertEqual(state['queue'],{})

    def test_inventory_and_official_only_mode(self):
        doc=cloud.official_late_link_document()
        rows=cloud.reviewed_late_official_links(doc)
        self.assertGreaterEqual(len(rows),20)
        state=cloud.fresh_state()
        cloud.seed_mode(state,'official_portal')
        for row in rows:
            self.assertIn(cloud.key(cloud.OFFICIAL_SCOPE+'|'+row['url']),state['queue'])
        state=cloud.fresh_state()
        cloud.seed_mode(state,'custom',URL)
        self.assertFalse(any(q.get('provenance')=='reviewed-official-source-link' for q in state['queue'].values()))

if __name__=='__main__':unittest.main()
