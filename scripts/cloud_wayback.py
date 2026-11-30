"""Resumable JP-only archival crawl. Public output is metadata only."""
import argparse,csv,json,re,time,urllib.error,urllib.request
from datetime import datetime,timezone
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode,quote,urlsplit
from import_common import *
from fetch_wayback_site import Fetcher,StopImport,save_manifest
from import_wayback import recover
ROOT=Path(__file__).resolve().parents[1]
GAME=re.compile(r'パンドラ\s*サーガ|pandora\s*saga|パンサガ|ぱんさが',re.I)
KANA=re.compile(r'[\u3041-\u3096\u30a1-\u30fa]')
LINKS=re.compile(r'相互リンク|リンク集|友達|フレンド|クラン|ギルド|掲示板|リンク|バナー|\bリンク\b|\blinks?\b|\bbbs\b',re.I)
PRIVATE_LINK=re.compile(r'メンバー(?:専用)?掲示板|メンバー専用|メンバーのみ|ギルド(?:専用|メンバー専用)掲示板|クラン(?:専用|メンバー専用)掲示板|会員専用|パスワード(?:制|保護)|members?[- ]only',re.I)
PRIVATE_HOSTS={'iktusn0124.bbs.fc2.com'}
def known_private(url):
    u=urlsplit(url)
    return u.hostname in PRIVATE_HOSTS or u.hostname=='ash.jp' and bool(re.match(r'^/~tukuyomi/cgi-bin/gate(?:/|$)',u.path))
PLATFORM={'wikiwiki.jp','atwiki.jp','gamerch.com','seesaawiki.jp','ameblo.jp','blog.goo.ne.jp','blog.livedoor.jp','plaza.rakuten.co.jp','jbbs.livedoor.jp','jbbs.shitaraba.net','mmo-station.com','geocities.jp','1st.geocities.jp','www.geocities.jp','kakuyomu.jp'}
OFFICIAL=['444','213','283','296','298','300','302','304','306','308','310','312','313','307','309','311','314','214','215','188','282','285','287','290','293','294']
LAST_YEAR=str(datetime.now(timezone.utc).year)
MULTITOPIC={'ja.wikipedia.org','www.onlinegamer.jp','onlinegamer.jp','www.ngbm.netgamebm.com','netgamebm.com','www.inside-games.jp','news.livedoor.com','headlock.jp','japan.gamespot.com','ms-onlinegame.com','onlinegamech.com','megalodon.jp','www.gameplanet.jp','www.gameoo.jp','chibicon.net','ash.jp'}
NO_CRAWL={'youtube.com','www.youtube.com','youtu.be','google.com','www.google.com','google.co.jp','www.google.co.jp','twitter.com','x.com','facebook.com','www.facebook.com','web.archive.org','archive.org','www.archive.org','amazon.co.jp','www.amazon.co.jp'}
MODES=['notice_6729','official_portal','fan_sites_55','guilds_and_blogs','forums_and_bbs','discover_new_jp_sites','all_jp_sources','custom','bootstrap']
EXACT_MIXED={'game.watch.impress.co.jp','noskill.blog113.fc2.com','walkure.seesaa.net'}
def narrowed_scope(url):
    u=urlsplit(url);h=u.hostname or '';path=u.path.rstrip('/')
    if h=='ash.jp':
        m=re.match(r'^/(~[^/]+)(?:/|$)',u.path)
        return h+'/'+m[1]+'/' if m else None
    if h=='guild.mmo-station.com':
        m=re.match(r'^/room/(\d+)(?:/|$)',u.path)
        return h+'/room/'+m[1]+'/' if m else None
    if h=='kakuyomu.jp':
        m=re.match(r'^/works/\d+/episodes/\d+
    u=urlsplit(url);h=u.hostname or '';parts=[p for p in u.path.split('/') if p]
    if h in NO_CRAWL or excluded_source_host(h):return None
    narrow=narrowed_scope(url)
    if narrow is not False:return narrow
    if h=='w.atwiki.jp' and u.path.startswith('/netgame/'):return h+u.path.rstrip('/')
    if h=='pandorasaga.com' or h.endswith('.pandorasaga.com'):return 'pandorasaga.com/'
    if h in MULTITOPIC:
        return h+u.path.rstrip('/') if parts else None
    if h=='www.kyodemo.net':
        m=re.match(r'^/sdemo/r/[^/]+/\d+',u.path)
        return h+m[0]+'/' if m else None
    if h.endswith(('.2ch.net','.5ch.net','.5ch.io','.2ch.sc')) or h in ('2ch.net','5ch.net','5ch.io','2ch.sc'):
        m=re.match(r'^/(?:test/read\.cgi|read\.cgi)/[^/]+/\d+',u.path)
        return h+m[0]+'/' if m else None
    if h in ('jbbs.livedoor.jp','jbbs.shitaraba.net'):
        m=re.match(r'^/(?:bbs/read\.cgi/)?([^/]+/\d+)(?:/|$)',u.path)
        return h+'/'+m[1]+'/' if m else None
    if h in PLATFORM or h.endswith(('.atwiki.jp','.gamerch.com')) or h in ('wiki.livedoor.jp','guild.mmo-station.com','www2.tbb.t-com.ne.jp','www.sns-park.com','www2.atpaint.jp') or h.startswith(('www12.ocn.ne.jp','www2.hp-ez.com','www11.atpages.jp','www16.atpages.jp','www11.uploader.jp','www6.uploader.jp')):
        if not parts:return None
        count=2 if h=='seesaawiki.jp' and parts[0]=='w' or h=='atwiki.jp' and parts[0]=='wiki' else 1
        if h=='www2.hp-ez.com' and parts[0]=='hp' or h=='kakuyomu.jp' or h.endswith('.atwiki.jp') and parts[0]=='wiki':count=2
        return h+'/'+ '/'.join(parts[:count])+'/'
    if h in ('4gamer.net','www.4gamer.net'):
        return h+'/games/042/G004203/' if u.path.startswith('/games/042/G004203/') else None
    if h in ('mmoinfo.net','www.mmoinfo.net'):
        if u.path.startswith('/news/press/pandorasaga/'):return h+'/news/press/pandorasaga/'
        if u.path=='/ranking/votec.cgi' and re.search(r'(?:^|&)item=6886(?:&|$)',u.query):return h+u.path+'?'+u.query
        return None
    return h+'/' if h else None
def within(url,sc,kind='page'):
    u=urlsplit(url);h=u.hostname or '';host,path=sc.split('/',1)
    if excluded_source_host(h) or excluded_source_host(host):return False
    if host in ('pandorasaga.com','www.pandorasaga.com') and (h=='pandorasaga.com' or h.endswith('.pandorasaga.com')):return True
    if h!=host:return False
    if kind=='asset' and h=='wikiwiki.jp' and (u.path.startswith('/common/assets/') or u.path=='/common/user-favicon.ico'):
        return Path(u.path).suffix.lower() in ASSET_SUFFIXES
    prefix='/'+path
    if '?' in prefix:return u.path.rstrip('/')+'?'+u.query==prefix.rstrip('/') or u.path+'?'+u.query==prefix
    if not sc.endswith('/'):
        return u.path.rstrip('/')==prefix.rstrip('/')
    if u.path.rstrip('/')==prefix.rstrip('/') or u.path.startswith(prefix):return True
    return h in ('jbbs.livedoor.jp','jbbs.shitaraba.net') and u.path.startswith('/bbs/read.cgi/'+path)
def skip(url):
    if excluded(url) or excluded_source(url) or known_private(url):return True
    u=urlsplit(url)
    return bool(re.search(r'(?:^|[&])(?:token|access_token|auth|session|sessionid|sid|key|password|passwd|email|code)=',u.query,re.I) or re.search(r'(?:^|[?&])(?:cmd|plugin|action)=(?:edit|diff|upload|attach|login|search|new|backup|delete|rss|trackback)',u.query,re.I)
        or re.search(r'(?:^|/)(?:edit|login|admin|wp-admin|feed|rss|config/plugin)(?:/|$)',u.path,re.I))
def language(soup):
    lang=str(soup.html.get('lang') or '').lower() if soup.html else ''
    txt=' '.join((soup.body or soup).stripped_strings)
    kana=len(KANA.findall(txt));han=len(re.findall(r'[\u3400-\u9fff]',txt))
    latin=len(re.findall(r'[A-Za-z]',txt));ko=len(re.findall(r'[\uac00-\ud7af]',txt))
    if lang and not (lang=='ja' or lang.startswith(('ja-','ja_'))):return False,'explicit-non-japanese'
    if ko>kana or kana<12 or (not lang.startswith('ja') and kana+han<latin*.35):return False,'insufficient-japanese'
    return True,'japanese-content'
def relevant(soup,url,verified):
    title=soup.title.get_text(' ',strip=True) if soup.title else ''
    body=(soup.body or soup).get_text(' ',strip=True)
    return bool(GAME.search(title+' '+body[:150000]) or verified or (urlsplit(url).hostname or '')=='pandorasaga.com' or (urlsplit(url).hostname or '').endswith('.pandorasaga.com'))
def private_targets(soup,url):
    for t in soup.find_all('a',href=True):
        label=t.get_text(' ',strip=True)+' '+ ' '.join(str(x.get('alt') or '') for x in t.find_all('img'))
        target=original(t['href'],url)
        if target and PRIVATE_LINK.search(label):yield target

def candidates(soup,url):
    for t in soup.find_all('a',href=True):
        label=t.get_text(' ',strip=True)+' '+ ' '.join(str(x.get('alt') or '') for x in t.find_all('img'))
        parent=t.parent.get_text(' ',strip=True)[:300] if t.parent else ''
        target=original(t['href'],url)
        if target and not PRIVATE_LINK.search(label) and not skip(target) and safe_scope(target) and safe_scope(target)!=safe_scope(url) and (GAME.search(label) or LINKS.search(label+' '+parent)):
            yield target
def index_parse(raw):
    records=[];cursor=None;after=False
    for line in raw.decode('utf-8').splitlines():
        if not line.strip():after=True;continue
        if after:
            if cursor is not None:raise ValueError('multiple CDX cursors')
            cursor=line.strip();continue
        parts=line.split()
        if len(parts)!=4 or not re.fullmatch(r'\d{14}',parts[0]):raise ValueError('unexpected CDX row')
        stamp,url,mime,status=parts
        if status=='200' and '2007'<=stamp[:4]<=LAST_YEAR:records.append((stamp,url,mime))
    return records,cursor
def availability_capture(payload,requested):
    """Availability is a hint, not proof of HTML retrieval."""
    closest=payload.get('archived_snapshots',{}).get('closest',{})
    if not closest.get('available') or str(closest.get('status'))!='200':return None
    stamp,url=snapshot_parts(closest.get('url',''))
    if not stamp or not url or stamp!=closest.get('timestamp') or not '2007'<=stamp[:4]<=LAST_YEAR:return None
    a,b=urlsplit(requested),urlsplit(url)
    # A scheme upgrade is allowed, but never silently substitute a different page.
    if (a.hostname,a.path.rstrip('/'),a.query)!=(b.hostname,b.path.rstrip('/'),b.query) or skip(url):return None
    return stamp

class NoAvailabilityRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise ValueError('Availability redirect blocked')

class CloudFetcher(Fetcher):
    max_year=LAST_YEAR
    def __init__(self,*args,wall_seconds=720,**kwargs):
        super().__init__(*args,**kwargs)
        self.deadline=time.monotonic()+wall_seconds
        self.availability_opener=urllib.request.build_opener(NoAvailabilityRedirect())
    def check_budget(self):
        if self.requests>=self.limit:raise StopImport('request budget reached')
        if time.monotonic()+self.timeout+max(0,self.delay-(time.monotonic()-self.last))>=self.deadline:raise StopImport('wall-clock budget reached')
    def get(self,url):
        self.check_budget()
        return super().get(url)
    def availability(self,url,stamp):
        self.check_budget()
        time.sleep(max(0,self.delay-(time.monotonic()-self.last)))
        self.last=time.monotonic();self.requests+=1
        endpoint='https://archive.org/wayback/available?'+urlencode({'url':url,'timestamp':stamp})
        try:
            with self.availability_opener.open(urllib.request.Request(endpoint,headers={'User-Agent':'PandoraSagaResearch/1.0'}),timeout=self.timeout) as res:
                if urlsplit(res.geturl()).hostname!='archive.org':raise ValueError('unexpected availability host')
                raw=res.read(128*1024+1)
                if len(raw)>128*1024:raise ValueError('availability response too large')
                return availability_capture(json.loads(raw),url)
        except urllib.error.HTTPError as e:
            if e.code in (403,429,503):raise StopImport('Availability HTTP '+str(e.code)+'; stopped safely') from e
            raise
    def index(self,params):
        self.check_budget()
        time.sleep(max(0,self.delay-(time.monotonic()-self.last)))
        self.last=time.monotonic();self.requests+=1
        url='https://web.archive.org/cdx/search/cdx?'+urlencode(params)
        try:
            with self.opener.open(urllib.request.Request(url,headers={'User-Agent':'PandoraSagaResearch/1.0'}),timeout=self.timeout) as res:
                if urlsplit(res.geturl()).hostname!=ARCHIVE:raise ValueError('unexpected CDX host')
                raw=res.read(2*1024*1024+1)
                if len(raw)>2*1024*1024:raise ValueError('CDX response too large')
                return index_parse(raw)
        except urllib.error.HTTPError as e:
            if e.code in (403,429,503):raise StopImport('CDX HTTP '+str(e.code)+'; stopped safely') from e
            raise
def queue_add(state,url,stamp='20101128',kind='page',scope_hint=None,provenance='registry',priority=20):
    ts,u=snapshot_parts(url)
    if not u or skip(u) or u in state.get('privateTargets',[]):return False
    sc=scope_hint or safe_scope(u)
    if not sc or excluded_source_host(sc.split('/',1)[0]):return False
    external=not within(u,sc,kind)
    if external and not (kind=='asset' and scope_hint and provenance.startswith(('internal:','css:')) and Path(urlsplit(u).path).suffix.lower() in ASSET_SUFFIXES):return False
    ident=key(sc+'|'+u)
    if ident in state['queue']:return False
    state['queue'][ident]={'url':u,'stamp':ts or stamp,'scope':sc,'kind':kind,'provenance':provenance,'priority':priority,'status':'pending','attempts':0,'externalAsset':external}
    return True
def seed_mode(state,mode,custom=None):
    rows={}
    for filename in ['sources.csv','sources-extra.csv']:
        with (ROOT/'data'/filename).open(encoding='utf-8-sig',newline='') as h:
            rows.update({r['id']:r for r in csv.DictReader(h)})
    ev=json.loads((ROOT/'data/archive-evidence.json').read_text(encoding='utf-8'))
    ss={x['id']:x.get('snapshot',{}) for x in ev['results']}
    fans=json.loads((ROOT/'data/registered-fansites.json').read_text(encoding='utf-8'))['sites']
    def add(rid,p):
        if rid not in rows:return
        s=ss.get(rid,{}) or {};url=s.get('url') if s.get('available') else rows[rid]['url']
        queue_add(state,url or rows[rid]['url'],provenance='registry:'+rid,priority=p)
    # Reuse exact dates from the user's verified previous downloads, without
    # asserting that an archive replay is still available or already translated.
    known=json.loads((ROOT/'data/confirmed-import-captures.json').read_text(encoding='utf-8'))['rows']
    for row in known:
        k=row['kind'];url=row['url'];stamp=row['timestamp']
        if not (mode=='all_jp_sources' or mode=='bootstrap' and k in ('official','wiki') or mode=='official_portal' and k=='official' or mode in ('fan_sites_55','guilds_and_blogs') and k=='fan' or mode=='notice_6729' and 'id=6729' in url):continue
        queue_add(state,url,stamp,provenance='user-confirmed-capture',priority=0 if 'id=6729' in url else 3 if k=='official' else 4)
        sc=safe_scope(url)
        if sc:
            q=state['queue'].get(key(sc+'|'+url))
            if q and q['status']!='accepted' and q.get('stamp')!=stamp:
                q.update(stamp=stamp,priority=min(q['priority'],3),status='pending',attempts=0,provenance='user-confirmed-capture')
    if mode=='custom':
        if not custom:raise ValueError('custom requires domain or URL')
        u=custom if '://' in custom else 'https://'+custom
        _,actual=snapshot_parts(u)
        if not actual or excluded_source(actual):raise ValueError('custom URL excluded or invalid')
        queue_add(state,u,priority=0,provenance='custom');return
    if mode in ('notice_6729','bootstrap'):add('444',0)
    if mode in ('official_portal','bootstrap','all_jp_sources'):
        for rid in OFFICIAL:add(rid,1 if mode!='all_jp_sources' else 3)
        for rid,row in rows.items():
            h=urlsplit(row['url']).hostname or ''
            if h=='pandorasaga.com' or h.endswith('.pandorasaga.com'):add(rid,10)
    if mode in ('fan_sites_55','all_jp_sources'):
        for x in fans:add(x['id'],5)
    for rid,row in rows.items():
        cat=row['category'].lower();h=urlsplit(row['url']).hostname or ''
        guild=bool(re.search('клан|гильд|блог|фан',cat))
        forum=bool(re.search('форум|тред|bbs',cat)) or any(x in h for x in ('2ch.','5ch.','jbbs.','mmo-station.'))
        if mode=='all_jp_sources' or mode in ('guilds_and_blogs','bootstrap','discover_new_jp_sites') and guild or mode in ('forums_and_bbs','bootstrap','discover_new_jp_sites') and forum:add(rid,4 if mode!='all_jp_sources' else 12)
    if mode in ('bootstrap','discover_new_jp_sites','all_jp_sources','guilds_and_blogs','forums_and_bbs'):
        for row in json.loads((ROOT/'data/cloud-discovery-seeds.json').read_text(encoding='utf-8'))['candidates']:
            queue_add(state,row['url'],row.get('date','20101128'),provenance='search:'+row['query'],priority=2)
def prune_excluded(state):
    """Remove excluded hosts from active queue, including cross-site assets.
    Existing encrypted packages and historical source registry remain unchanged."""
    removed=[i for i,q in state['queue'].items() if excluded_source(q['url']) or excluded_source_host(q['scope'].split('/',1)[0]) or q.get('actual') and excluded_source(q['actual'])]
    for i in removed:del state['queue'][i]
    indexes=[sc for sc in state['index'] if excluded_source_host(sc.split('/',1)[0])]
    for sc in indexes:del state['index'][sc]
    state['verifiedScopes']=[sc for sc in state['verifiedScopes'] if not excluded_source_host(sc.split('/',1)[0])]
    return {'queue':len(removed),'indexes':len(indexes)}
def prune_private(state):
    private=set(state.get('privateTargets',[]))
    remove=[i for i,q in state['queue'].items() if known_private(q['url']) or q['url'] in private or q.get('actual') and (known_private(q['actual']) or q['actual'] in private)]
    for i in remove:del state['queue'][i]
    scopes=[sc for sc in state['index'] if sc.split('/',1)[0] in PRIVATE_HOSTS]
    for sc in scopes:del state['index'][sc]
    state['verifiedScopes']=[sc for sc in state['verifiedScopes'] if sc.split('/',1)[0] not in PRIVATE_HOSTS]
    return len(remove)
def migrate_scopes(state):
    """Narrow old broad shared-host scopes without discarding encrypted history."""
    def broad(sc):
        return (sc in ('ash.jp/','guild.mmo-station.com/room/','blog.livedoor.jp/botnews/','blog.livedoor.jp/mmo_matome/','plaza.rakuten.co.jp/seiryuweb/','game.watch.impress.co.jp/','noskill.blog113.fc2.com/','walkure.seesaa.net/')
                or bool(re.fullmatch(r'kakuyomu\.jp/works/\d+/',sc)))
    old=state['queue'];new={};mapping={};by_parent={}
    for q in old.values():
        if q['kind']=='page' and broad(q['scope']):
            sc=safe_scope(q['url'])
            if sc and not broad(sc):
                mapping.setdefault(q['scope'],set()).add(sc)
                by_parent[key(q['url'])]=sc
    moved=removed=0;verified=set(state['verifiedScopes'])
    verified={sc for sc in verified if not broad(sc)}
    for ident,q in old.items():
        sc=q['scope']
        if broad(sc):
            if q['kind']=='page':target=safe_scope(q['url'])
            else:
                parent=q.get('provenance','').split(':',1)[-1]
                target=by_parent.get(parent)
                if not target and len(mapping.get(sc,set()))==1:target=next(iter(mapping[sc]))
            if not target or broad(target):
                removed+=1;continue
            q={**q,'scope':target,'externalAsset':not within(q['url'],target,q['kind'])}
            if q['kind']=='page' and q['externalAsset']:
                removed+=1;continue
            ident=key(target+'|'+q['url']);moved+=1
        prior=new.get(ident)
        if prior is None or (q['status']=='accepted',bool(q.get('retained')))>(prior['status']=='accepted',bool(prior.get('retained'))):new[ident]=q
    for q in new.values():
        if q['kind']=='page' and q['status']=='accepted':verified.add(q['scope'])
    indexes=[sc for sc in state['index'] if broad(sc)]
    for sc in indexes:del state['index'][sc]
    state['queue']=new;state['verifiedScopes']=sorted(verified)
    return {'moved':moved,'removed':removed,'resetIndexes':len(indexes)}
def fresh_state():return {'version':1,'queue':{},'index':{},'verifiedScopes':[],'privateTargets':[]}
def save(path,obj):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)
def replay(q):
    return 'https://web.archive.org/web/'+q['stamp']+'id_/'+quote(q['url'],safe=":/?&=;%+,$!~*'()@[]")
def run(args,fetch):
    state=json.loads(args.state.read_text(encoding='utf-8')) if args.state.exists() else fresh_state()
    assert state['version']==1
    removed=prune_excluded(state)
    private_removed=prune_private(state)
    scope_migration=migrate_scopes(state)
    seed_mode(state,args.mode,args.url)
    if args.retain:
        for q in state['queue'].values():
            if q['status']=='accepted' and not q.get('retained'):q.update(status='pending',attempts=0,stamp=q.get('capture',q['stamp']),priority=min(q['priority'],2))
    initial=len(state['queue']);verified=set(state['verifiedScopes']);reports=[]
    # Persist all modes in one queue but constrain a targeted run to its selected scopes.
    selection=fresh_state();seed_mode(selection,args.mode,args.url)
    selected_scopes={q['scope'] for q in selection['queue'].values()}
    if args.mode=='notice_6729':selected_urls={q['url'] for q in selection['queue'].values()}
    else:selected_urls=None
    def eligible(q):
        if skip(q['url']) or q['url'] in state.get('privateTargets',[]) or excluded_source_host(q['scope'].split('/',1)[0]):return False
        if args.mode in ('all_jp_sources','bootstrap','discover_new_jp_sites'):return True
        if selected_urls is not None:return q['url'] in selected_urls or q['kind']=='asset' and q['scope'] in selected_scopes
        return q['scope'] in selected_scopes
    args.output.mkdir(parents=True,exist_ok=True)
    stop=None
    run_seen=set();availability_checks=0;availability_hits=0
    def checkpoint():
        state['verifiedScopes']=sorted(verified);save(args.state,state)
    def capture(q):
        nonlocal private_removed
        q['attempts']+=1
        raw,mime,charset,final,stamp,actual=fetch.get(replay(q))
        if sum(x['bytes'] for x in reports)+len(raw)>64*1024*1024:raise StopImport('raw byte budget reached')
        if excluded_source(actual):raise ValueError('redirect to excluded domain')
        if known_private(actual) or actual in state.get('privateTargets',[]):raise ValueError('redirect to member-only resource')
        if q.get('externalAsset'):
            if urlsplit(actual)[1:]!=urlsplit(q['url'])[1:]:raise ValueError('external asset redirected to a different resource')
        elif not within(actual,q['scope'],q['kind']):raise ValueError('redirect outside intended site')
        fmt,ext=classify(raw,mime,actual,q['kind'])
        if not ext:raise ValueError(fmt)
        if fmt=='html':
            soup,_=parse(raw,charset)
            ok,reason=language(soup)
            if not ok:q.update(status='rejected-language',reason=reason);return
            if not relevant(soup,actual,q['scope'] in verified):
                q.update(status='rejected-topic',reason='no game evidence');return
            verified.add(q['scope'])
            state['privateTargets']=sorted(set(state.get('privateTargets',[]))|set(private_targets(soup,actual)))
            private_removed+=prune_private(state)
            for u,k in links(soup,actual):
                queue_add(state,u,stamp,k,q['scope'],'internal:'+key(q['url']),15 if k=='page' else 8)
            for u in candidates(soup,actual):
                queue_add(state,u,stamp,provenance='link:'+key(q['url']),priority=25)
        elif q['scope'] not in verified:
            q.update(status='pending',reason='wait for JP page');return
        elif fmt=='css':
            content,_=decode(raw,charset)
            for ref in css_refs(content):
                u=original(ref,actual)
                if u:queue_add(state,u,stamp,'asset',q['scope'],'css:'+key(q['url']),8)
        folder=args.output/(re.sub(r'[^a-zA-Z0-9._-]+','-',q['scope'])[:70]+'-'+key(q['scope'])[:8])
        folder.mkdir(exist_ok=True);(folder/'raw').mkdir(exist_ok=True)
        p=folder/'manifest.json'
        m=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {'version':1,'scope':q['scope'],'records':{}}
        k=key(q['url']);rel='raw/'+k+'.bin';(folder/rel).write_bytes(raw)
        clean=('pages/' if fmt=='html' else 'assets/')+k+ext if fmt in ('html','css','image','font') else None
        m['records'][q['url']]={'status':'downloaded','requested':q['url'],'actual':actual,'timestamp':stamp,'replay':final,'mime':mime,'charset':charset,'format':fmt,'raw':rel,'clean':clean,'bytes':len(raw),'sha256':digest(raw)}
        save_manifest(folder,m)
        q.update(status='accepted',actual=actual,capture=stamp,format=fmt,bytes=len(raw),sha256=digest(raw),retained=False,period='historical' if stamp[:4]<='2020' else 'post-service-capture')
        reports.append({'url':q['url'],'format':fmt,'capture':stamp,'sha256':digest(raw),'bytes':len(raw)})
    def fetch_pending(limit,roots=False):
        nonlocal stop,availability_checks,availability_hits
        processed=0
        while processed<limit and not stop:
            pending=[(i,q) for i,q in state['queue'].items() if i not in run_seen and q['status'] in ('pending','retry') and eligible(q) and (not roots or q['priority']<=5) and (q['kind']=='page' or q['scope'] in verified)]
            if not pending:break
            # Give retries a bounded share without starving new discoveries.
            ident,q=min(pending,key=lambda x:(x[1]['priority']+min(x[1]['attempts'],3)*4,x[1]['attempts'],x[0]))
            run_seen.add(ident);processed+=1
            prior_attempts=q['attempts']
            try:
                # A limited nearest-capture lookup is useful after a failed replay.
                # It does not replace full CDX enumeration. Never discard an exact
                # previously verified date or override a service rate-limit stop.
                reason=q.get('reason','').lower()
                if (q['status']=='retry' and q.get('provenance')!='user-confirmed-capture'
                    and not q.get('availabilityChecked') and availability_checks<min(6,max(1,args.budget//8))
                    and hasattr(fetch,'availability') and ('404' in reason or 'timed out' in reason)):
                    availability_checks+=1
                    try:
                        hint=fetch.availability(q['url'],q['stamp'])
                        q['availabilityChecked']=True
                        if hint:
                            availability_hits+=1
                            q['stamp']=hint;q['availabilityHint']=hint
                        else:q['availabilityHint']=None
                    except StopImport:raise
                    except Exception as e:q['availabilityError']=str(e)[:160]
                capture(q)
            except StopImport as e:
                stop=str(e)
                q['attempts']=prior_attempts
            except Exception as e:
                q['reason']=str(e)[:250];q['status']='retry' if q['attempts']<3 else 'unresolved'
            print('capture',q['status'],q['url'],flush=True)
            checkpoint()
    checkpoint()
    fetch_pending(min(12,max(1,args.budget//3)),roots=True)
    if not stop and args.mode!='notice_6729':
        scopes=sorted({q['scope'] for q in state['queue'].values() if q['kind']=='page' and eligible(q)},key=lambda x:(state['index'].get(x,{}).get('attempts',0),min(q['priority'] for q in state['queue'].values() if q['scope']==x),x))
        index_count=0
        # When all recent CDX attempts fail, reserve more requests for replay.
        recent=state.get('lastIndexResult',{})
        index_budget=min(args.index_pages,2) if recent.get('attempted',0)>=2 and recent.get('succeeded',0)==0 else args.index_pages
        index_succeeded=0
        for sc in scopes:
            if index_count>=index_budget or stop:break
            old=state['index'].get(sc,{})
            if old.get('complete') or old.get('attempts',0)>=3 and old.get('error'):continue
            index_count+=1
            params={'url':sc,'matchType':'prefix','from':'2007','to':LAST_YEAR,'filter':'statuscode:200','fl':'timestamp,original,mimetype,statuscode','collapse':'urlkey','limit':str(args.index_limit),'showResumeKey':'true'}
            if old.get('cursor'):params['resumeKey']=old['cursor']
            if sc=='pandorasaga.com/':params.update(url='pandorasaga.com',matchType='domain')
            elif not sc.endswith('/'):params.update(matchType='exact')
            try:
                rows,cursor=fetch.index(params)
                if cursor and cursor==old.get('cursor'):raise ValueError('CDX cursor did not advance')
                for stamp,url,mime in rows:
                    u=original(url)
                    if not u:continue
                    kind='page' if mime in ('text/html','application/xhtml+xml','warc/revisit') else 'asset'
                    if kind=='asset' and not (mime.startswith('image/') or mime in ('text/css','application/javascript','text/javascript') or Path(urlsplit(u).path).suffix.lower() in ASSET_SUFFIXES):continue
                    if within(u,sc,kind):
                        ident=key(sc+'|'+u)
                        if ident in state['queue'] and state['queue'][ident]['status'] in ('retry','unresolved','pending'):
                            q=state['queue'][ident]
                            if q['stamp']!=stamp and q.get('provenance')!='user-confirmed-capture':q.update(stamp=stamp,status='pending',attempts=0)
                        else:queue_add(state,u,stamp,kind,sc,'cdx:'+sc,18 if kind=='page' else 9)
                state['index'][sc]={'attempts':old.get('attempts',0)+1,'cursor':cursor,'complete':not cursor,'rows':old.get('rows',0)+len(rows)}
                index_succeeded+=1
                print('CDX',sc,'rows',len(rows),'complete',not cursor,flush=True)
            except StopImport as e:
                # Preserve the global rate-limit stop. A single CDX failure must
                # not cause lost progress; the next run resumes the same cursor.
                stop=str(e)
            except Exception as e:
                state['index'][sc]={**old,'attempts':old.get('attempts',0)+1,'error':str(e)[:250]}
                print('CDX error',sc,str(e)[:150],flush=True)
            checkpoint()
        state['lastIndexResult']={'attempted':index_count,'succeeded':index_succeeded}
    if not stop:fetch_pending(args.budget)
    checkpoint()
    cleanup=[]
    if list(args.output.glob('*/manifest.json')):cleanup=recover(args.output,args.package)
    summary={'mode':args.mode,'excludedRemoved':removed,'privateRemoved':private_removed,'scopeMigration':scope_migration,'requests':fetch.requests,'availabilityChecks':availability_checks,'availabilityHits':availability_hits,'stop':stop,'queueBefore':initial,'queueAfter':len(state['queue']),'statusCounts':dict(Counter(q['status'] for q in state['queue'].values())),'acceptedThisRun':dict(Counter(x['format'] for x in reports)),'cleanPages':sum(x.get('pages',0) for x in cleanup),'verifiedScopes':len(verified),'cdxComplete':sum(bool(x.get('complete')) for x in state['index'].values()),'cdxChecked':len(state['index']),'cleanup':cleanup,'captures':reports,'storage':'private-retention-requested' if args.retain else 'ephemeral-source-metadata-only'}
    save(args.report,summary);print('CLOUD_RESULT',json.dumps({k:v for k,v in summary.items() if k not in ('captures','cleanup')},ensure_ascii=False),flush=True)
    return summary
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--mode',choices=MODES,default='bootstrap');p.add_argument('--url')
    for k in ('state','report','output','package'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--budget',type=int,default=45);p.add_argument('--index-pages',type=int,default=5);p.add_argument('--index-limit',type=int,default=100)
    p.add_argument('--retain',action='store_true');a=p.parse_args()
    if not 1<=a.budget<=150 or not 1<=a.index_pages<=15 or not 1<=a.index_limit<=500:p.error('invalid bounded budget')
    run(a,CloudFetcher(2.5,12,10*1024*1024,a.budget))
if __name__=='__main__':main()
,path)
        return h+path if m else None
    if h=='blog.livedoor.jp' and re.match(r'^/(?:botnews|mmo_matome)(?:/|$)',u.path):
        return h+path+('?' + u.query if u.query else '') if '/archives/' in path else None
    if h=='plaza.rakuten.co.jp' and re.match(r'^/seiryuweb(?:/|$)',u.path):
        return h+path+('?' + u.query if u.query else '') if '/diary/' in path else None
    if h in EXACT_MIXED:
        return h+(path or '/')+('?' + u.query if u.query else '') if path or u.query else None
    return False

def safe_scope(url):
    u=urlsplit(url);h=u.hostname or '';parts=[p for p in u.path.split('/') if p]
    if h in NO_CRAWL or excluded_source_host(h):return None
    if h=='w.atwiki.jp' and u.path.startswith('/netgame/'):return h+u.path.rstrip('/')
    if h=='pandorasaga.com' or h.endswith('.pandorasaga.com'):return 'pandorasaga.com/'
    if h in MULTITOPIC:
        return h+u.path.rstrip('/') if parts else None
    if h=='www.kyodemo.net':
        m=re.match(r'^/sdemo/r/[^/]+/\d+',u.path)
        return h+m[0]+'/' if m else None
    if h.endswith(('.2ch.net','.5ch.net','.5ch.io','.2ch.sc')) or h in ('2ch.net','5ch.net','5ch.io','2ch.sc'):
        m=re.match(r'^/(?:test/read\.cgi|read\.cgi)/[^/]+/\d+',u.path)
        return h+m[0]+'/' if m else None
    if h in ('jbbs.livedoor.jp','jbbs.shitaraba.net'):
        m=re.match(r'^/(?:bbs/read\.cgi/)?([^/]+/\d+)(?:/|$)',u.path)
        return h+'/'+m[1]+'/' if m else None
    if h in PLATFORM or h.endswith(('.atwiki.jp','.gamerch.com')) or h in ('wiki.livedoor.jp','guild.mmo-station.com','www2.tbb.t-com.ne.jp','www.sns-park.com','www2.atpaint.jp') or h.startswith(('www12.ocn.ne.jp','www2.hp-ez.com','www11.atpages.jp','www16.atpages.jp','www11.uploader.jp','www6.uploader.jp')):
        if not parts:return None
        count=2 if h=='seesaawiki.jp' and parts[0]=='w' or h=='atwiki.jp' and parts[0]=='wiki' else 1
        if h=='www2.hp-ez.com' and parts[0]=='hp' or h=='kakuyomu.jp' or h.endswith('.atwiki.jp') and parts[0]=='wiki':count=2
        return h+'/'+ '/'.join(parts[:count])+'/'
    if h in ('4gamer.net','www.4gamer.net'):
        return h+'/games/042/G004203/' if u.path.startswith('/games/042/G004203/') else None
    if h in ('mmoinfo.net','www.mmoinfo.net'):
        if u.path.startswith('/news/press/pandorasaga/'):return h+'/news/press/pandorasaga/'
        if u.path=='/ranking/votec.cgi' and re.search(r'(?:^|&)item=6886(?:&|$)',u.query):return h+u.path+'?'+u.query
        return None
    return h+'/' if h else None
def within(url,sc,kind='page'):
    u=urlsplit(url);h=u.hostname or '';host,path=sc.split('/',1)
    if excluded_source_host(h) or excluded_source_host(host):return False
    if host in ('pandorasaga.com','www.pandorasaga.com') and (h=='pandorasaga.com' or h.endswith('.pandorasaga.com')):return True
    if h!=host:return False
    if kind=='asset' and h=='wikiwiki.jp' and (u.path.startswith('/common/assets/') or u.path=='/common/user-favicon.ico'):
        return Path(u.path).suffix.lower() in ASSET_SUFFIXES
    prefix='/'+path
    if not sc.endswith('/'):
        if '?' in prefix:return u.path+'?'+u.query==prefix
        return u.path.rstrip('/')==prefix.rstrip('/')
    if u.path.rstrip('/')==prefix.rstrip('/') or u.path.startswith(prefix):return True
    return h in ('jbbs.livedoor.jp','jbbs.shitaraba.net') and u.path.startswith('/bbs/read.cgi/'+path)
def skip(url):
    if excluded(url) or excluded_source(url) or known_private(url):return True
    u=urlsplit(url)
    return bool(re.search(r'(?:^|[&])(?:token|access_token|auth|session|sessionid|sid|key|password|passwd|email|code)=',u.query,re.I) or re.search(r'(?:^|[?&])(?:cmd|plugin|action)=(?:edit|diff|upload|attach|login|search|new|backup|delete|rss|trackback)',u.query,re.I)
        or re.search(r'(?:^|/)(?:edit|login|admin|wp-admin|feed|rss|config/plugin)(?:/|$)',u.path,re.I))
def language(soup):
    lang=str(soup.html.get('lang') or '').lower() if soup.html else ''
    txt=' '.join((soup.body or soup).stripped_strings)
    kana=len(KANA.findall(txt));han=len(re.findall(r'[\u3400-\u9fff]',txt))
    latin=len(re.findall(r'[A-Za-z]',txt));ko=len(re.findall(r'[\uac00-\ud7af]',txt))
    if lang and not (lang=='ja' or lang.startswith(('ja-','ja_'))):return False,'explicit-non-japanese'
    if ko>kana or kana<12 or (not lang.startswith('ja') and kana+han<latin*.35):return False,'insufficient-japanese'
    return True,'japanese-content'
def relevant(soup,url,verified):
    title=soup.title.get_text(' ',strip=True) if soup.title else ''
    body=(soup.body or soup).get_text(' ',strip=True)
    return bool(GAME.search(title+' '+body[:150000]) or verified or (urlsplit(url).hostname or '')=='pandorasaga.com' or (urlsplit(url).hostname or '').endswith('.pandorasaga.com'))
def private_targets(soup,url):
    for t in soup.find_all('a',href=True):
        label=t.get_text(' ',strip=True)+' '+ ' '.join(str(x.get('alt') or '') for x in t.find_all('img'))
        target=original(t['href'],url)
        if target and PRIVATE_LINK.search(label):yield target

def candidates(soup,url):
    for t in soup.find_all('a',href=True):
        label=t.get_text(' ',strip=True)+' '+ ' '.join(str(x.get('alt') or '') for x in t.find_all('img'))
        parent=t.parent.get_text(' ',strip=True)[:300] if t.parent else ''
        target=original(t['href'],url)
        if target and not PRIVATE_LINK.search(label) and not skip(target) and safe_scope(target) and safe_scope(target)!=safe_scope(url) and (GAME.search(label) or LINKS.search(label+' '+parent)):
            yield target
def index_parse(raw):
    records=[];cursor=None;after=False
    for line in raw.decode('utf-8').splitlines():
        if not line.strip():after=True;continue
        if after:
            if cursor is not None:raise ValueError('multiple CDX cursors')
            cursor=line.strip();continue
        parts=line.split()
        if len(parts)!=4 or not re.fullmatch(r'\d{14}',parts[0]):raise ValueError('unexpected CDX row')
        stamp,url,mime,status=parts
        if status=='200' and '2007'<=stamp[:4]<=LAST_YEAR:records.append((stamp,url,mime))
    return records,cursor
def availability_capture(payload,requested):
    """Availability is a hint, not proof of HTML retrieval."""
    closest=payload.get('archived_snapshots',{}).get('closest',{})
    if not closest.get('available') or str(closest.get('status'))!='200':return None
    stamp,url=snapshot_parts(closest.get('url',''))
    if not stamp or not url or stamp!=closest.get('timestamp') or not '2007'<=stamp[:4]<=LAST_YEAR:return None
    a,b=urlsplit(requested),urlsplit(url)
    # A scheme upgrade is allowed, but never silently substitute a different page.
    if (a.hostname,a.path.rstrip('/'),a.query)!=(b.hostname,b.path.rstrip('/'),b.query) or skip(url):return None
    return stamp

class NoAvailabilityRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise ValueError('Availability redirect blocked')

class CloudFetcher(Fetcher):
    max_year=LAST_YEAR
    def __init__(self,*args,wall_seconds=720,**kwargs):
        super().__init__(*args,**kwargs)
        self.deadline=time.monotonic()+wall_seconds
        self.availability_opener=urllib.request.build_opener(NoAvailabilityRedirect())
    def check_budget(self):
        if self.requests>=self.limit:raise StopImport('request budget reached')
        if time.monotonic()+self.timeout+max(0,self.delay-(time.monotonic()-self.last))>=self.deadline:raise StopImport('wall-clock budget reached')
    def get(self,url):
        self.check_budget()
        return super().get(url)
    def availability(self,url,stamp):
        self.check_budget()
        time.sleep(max(0,self.delay-(time.monotonic()-self.last)))
        self.last=time.monotonic();self.requests+=1
        endpoint='https://archive.org/wayback/available?'+urlencode({'url':url,'timestamp':stamp})
        try:
            with self.availability_opener.open(urllib.request.Request(endpoint,headers={'User-Agent':'PandoraSagaResearch/1.0'}),timeout=self.timeout) as res:
                if urlsplit(res.geturl()).hostname!='archive.org':raise ValueError('unexpected availability host')
                raw=res.read(128*1024+1)
                if len(raw)>128*1024:raise ValueError('availability response too large')
                return availability_capture(json.loads(raw),url)
        except urllib.error.HTTPError as e:
            if e.code in (403,429,503):raise StopImport('Availability HTTP '+str(e.code)+'; stopped safely') from e
            raise
    def index(self,params):
        self.check_budget()
        time.sleep(max(0,self.delay-(time.monotonic()-self.last)))
        self.last=time.monotonic();self.requests+=1
        url='https://web.archive.org/cdx/search/cdx?'+urlencode(params)
        try:
            with self.opener.open(urllib.request.Request(url,headers={'User-Agent':'PandoraSagaResearch/1.0'}),timeout=self.timeout) as res:
                if urlsplit(res.geturl()).hostname!=ARCHIVE:raise ValueError('unexpected CDX host')
                raw=res.read(2*1024*1024+1)
                if len(raw)>2*1024*1024:raise ValueError('CDX response too large')
                return index_parse(raw)
        except urllib.error.HTTPError as e:
            if e.code in (403,429,503):raise StopImport('CDX HTTP '+str(e.code)+'; stopped safely') from e
            raise
def queue_add(state,url,stamp='20101128',kind='page',scope_hint=None,provenance='registry',priority=20):
    ts,u=snapshot_parts(url)
    if not u or skip(u) or u in state.get('privateTargets',[]):return False
    sc=scope_hint or safe_scope(u)
    if not sc or excluded_source_host(sc.split('/',1)[0]):return False
    external=not within(u,sc,kind)
    if external and not (kind=='asset' and scope_hint and provenance.startswith(('internal:','css:')) and Path(urlsplit(u).path).suffix.lower() in ASSET_SUFFIXES):return False
    ident=key(sc+'|'+u)
    if ident in state['queue']:return False
    state['queue'][ident]={'url':u,'stamp':ts or stamp,'scope':sc,'kind':kind,'provenance':provenance,'priority':priority,'status':'pending','attempts':0,'externalAsset':external}
    return True
def seed_mode(state,mode,custom=None):
    rows={}
    for filename in ['sources.csv','sources-extra.csv']:
        with (ROOT/'data'/filename).open(encoding='utf-8-sig',newline='') as h:
            rows.update({r['id']:r for r in csv.DictReader(h)})
    ev=json.loads((ROOT/'data/archive-evidence.json').read_text(encoding='utf-8'))
    ss={x['id']:x.get('snapshot',{}) for x in ev['results']}
    fans=json.loads((ROOT/'data/registered-fansites.json').read_text(encoding='utf-8'))['sites']
    def add(rid,p):
        if rid not in rows:return
        s=ss.get(rid,{}) or {};url=s.get('url') if s.get('available') else rows[rid]['url']
        queue_add(state,url or rows[rid]['url'],provenance='registry:'+rid,priority=p)
    # Reuse exact dates from the user's verified previous downloads, without
    # asserting that an archive replay is still available or already translated.
    known=json.loads((ROOT/'data/confirmed-import-captures.json').read_text(encoding='utf-8'))['rows']
    for row in known:
        k=row['kind'];url=row['url'];stamp=row['timestamp']
        if not (mode=='all_jp_sources' or mode=='bootstrap' and k in ('official','wiki') or mode=='official_portal' and k=='official' or mode in ('fan_sites_55','guilds_and_blogs') and k=='fan' or mode=='notice_6729' and 'id=6729' in url):continue
        queue_add(state,url,stamp,provenance='user-confirmed-capture',priority=0 if 'id=6729' in url else 3 if k=='official' else 4)
        sc=safe_scope(url)
        if sc:
            q=state['queue'].get(key(sc+'|'+url))
            if q and q['status']!='accepted' and q.get('stamp')!=stamp:
                q.update(stamp=stamp,priority=min(q['priority'],3),status='pending',attempts=0,provenance='user-confirmed-capture')
    if mode=='custom':
        if not custom:raise ValueError('custom requires domain or URL')
        u=custom if '://' in custom else 'https://'+custom
        _,actual=snapshot_parts(u)
        if not actual or excluded_source(actual):raise ValueError('custom URL excluded or invalid')
        queue_add(state,u,priority=0,provenance='custom');return
    if mode in ('notice_6729','bootstrap'):add('444',0)
    if mode in ('official_portal','bootstrap','all_jp_sources'):
        for rid in OFFICIAL:add(rid,1 if mode!='all_jp_sources' else 3)
        for rid,row in rows.items():
            h=urlsplit(row['url']).hostname or ''
            if h=='pandorasaga.com' or h.endswith('.pandorasaga.com'):add(rid,10)
    if mode in ('fan_sites_55','all_jp_sources'):
        for x in fans:add(x['id'],5)
    for rid,row in rows.items():
        cat=row['category'].lower();h=urlsplit(row['url']).hostname or ''
        guild=bool(re.search('клан|гильд|блог|фан',cat))
        forum=bool(re.search('форум|тред|bbs',cat)) or any(x in h for x in ('2ch.','5ch.','jbbs.','mmo-station.'))
        if mode=='all_jp_sources' or mode in ('guilds_and_blogs','bootstrap','discover_new_jp_sites') and guild or mode in ('forums_and_bbs','bootstrap','discover_new_jp_sites') and forum:add(rid,4 if mode!='all_jp_sources' else 12)
    if mode in ('bootstrap','discover_new_jp_sites','all_jp_sources','guilds_and_blogs','forums_and_bbs'):
        for row in json.loads((ROOT/'data/cloud-discovery-seeds.json').read_text(encoding='utf-8'))['candidates']:
            queue_add(state,row['url'],row.get('date','20101128'),provenance='search:'+row['query'],priority=2)
def prune_excluded(state):
    """Remove excluded hosts from active queue, including cross-site assets.
    Existing encrypted packages and historical source registry remain unchanged."""
    removed=[i for i,q in state['queue'].items() if excluded_source(q['url']) or excluded_source_host(q['scope'].split('/',1)[0]) or q.get('actual') and excluded_source(q['actual'])]
    for i in removed:del state['queue'][i]
    indexes=[sc for sc in state['index'] if excluded_source_host(sc.split('/',1)[0])]
    for sc in indexes:del state['index'][sc]
    state['verifiedScopes']=[sc for sc in state['verifiedScopes'] if not excluded_source_host(sc.split('/',1)[0])]
    return {'queue':len(removed),'indexes':len(indexes)}
def prune_private(state):
    private=set(state.get('privateTargets',[]))
    remove=[i for i,q in state['queue'].items() if known_private(q['url']) or q['url'] in private or q.get('actual') and (known_private(q['actual']) or q['actual'] in private)]
    for i in remove:del state['queue'][i]
    scopes=[sc for sc in state['index'] if sc.split('/',1)[0] in PRIVATE_HOSTS]
    for sc in scopes:del state['index'][sc]
    state['verifiedScopes']=[sc for sc in state['verifiedScopes'] if sc.split('/',1)[0] not in PRIVATE_HOSTS]
    return len(remove)
def fresh_state():return {'version':1,'queue':{},'index':{},'verifiedScopes':[],'privateTargets':[]}
def save(path,obj):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)
def replay(q):
    return 'https://web.archive.org/web/'+q['stamp']+'id_/'+quote(q['url'],safe=":/?&=;%+,$!~*'()@[]")
def run(args,fetch):
    state=json.loads(args.state.read_text(encoding='utf-8')) if args.state.exists() else fresh_state()
    assert state['version']==1
    removed=prune_excluded(state)
    private_removed=prune_private(state)
    seed_mode(state,args.mode,args.url)
    if args.retain:
        for q in state['queue'].values():
            if q['status']=='accepted' and not q.get('retained'):q.update(status='pending',attempts=0,stamp=q.get('capture',q['stamp']),priority=min(q['priority'],2))
    initial=len(state['queue']);verified=set(state['verifiedScopes']);reports=[]
    # Persist all modes in one queue but constrain a targeted run to its selected scopes.
    selection=fresh_state();seed_mode(selection,args.mode,args.url)
    selected_scopes={q['scope'] for q in selection['queue'].values()}
    if args.mode=='notice_6729':selected_urls={q['url'] for q in selection['queue'].values()}
    else:selected_urls=None
    def eligible(q):
        if skip(q['url']) or q['url'] in state.get('privateTargets',[]) or excluded_source_host(q['scope'].split('/',1)[0]):return False
        if args.mode in ('all_jp_sources','bootstrap','discover_new_jp_sites'):return True
        if selected_urls is not None:return q['url'] in selected_urls or q['kind']=='asset' and q['scope'] in selected_scopes
        return q['scope'] in selected_scopes
    args.output.mkdir(parents=True,exist_ok=True)
    stop=None
    run_seen=set();availability_checks=0;availability_hits=0
    def checkpoint():
        state['verifiedScopes']=sorted(verified);save(args.state,state)
    def capture(q):
        nonlocal private_removed
        q['attempts']+=1
        raw,mime,charset,final,stamp,actual=fetch.get(replay(q))
        if sum(x['bytes'] for x in reports)+len(raw)>64*1024*1024:raise StopImport('raw byte budget reached')
        if excluded_source(actual):raise ValueError('redirect to excluded domain')
        if known_private(actual) or actual in state.get('privateTargets',[]):raise ValueError('redirect to member-only resource')
        if q.get('externalAsset'):
            if urlsplit(actual)[1:]!=urlsplit(q['url'])[1:]:raise ValueError('external asset redirected to a different resource')
        elif not within(actual,q['scope'],q['kind']):raise ValueError('redirect outside intended site')
        fmt,ext=classify(raw,mime,actual,q['kind'])
        if not ext:raise ValueError(fmt)
        if fmt=='html':
            soup,_=parse(raw,charset)
            ok,reason=language(soup)
            if not ok:q.update(status='rejected-language',reason=reason);return
            if not relevant(soup,actual,q['scope'] in verified):
                q.update(status='rejected-topic',reason='no game evidence');return
            verified.add(q['scope'])
            state['privateTargets']=sorted(set(state.get('privateTargets',[]))|set(private_targets(soup,actual)))
            private_removed+=prune_private(state)
            for u,k in links(soup,actual):
                queue_add(state,u,stamp,k,q['scope'],'internal:'+key(q['url']),15 if k=='page' else 8)
            for u in candidates(soup,actual):
                queue_add(state,u,stamp,provenance='link:'+key(q['url']),priority=25)
        elif q['scope'] not in verified:
            q.update(status='pending',reason='wait for JP page');return
        elif fmt=='css':
            content,_=decode(raw,charset)
            for ref in css_refs(content):
                u=original(ref,actual)
                if u:queue_add(state,u,stamp,'asset',q['scope'],'css:'+key(q['url']),8)
        folder=args.output/(re.sub(r'[^a-zA-Z0-9._-]+','-',q['scope'])[:70]+'-'+key(q['scope'])[:8])
        folder.mkdir(exist_ok=True);(folder/'raw').mkdir(exist_ok=True)
        p=folder/'manifest.json'
        m=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {'version':1,'scope':q['scope'],'records':{}}
        k=key(q['url']);rel='raw/'+k+'.bin';(folder/rel).write_bytes(raw)
        clean=('pages/' if fmt=='html' else 'assets/')+k+ext if fmt in ('html','css','image','font') else None
        m['records'][q['url']]={'status':'downloaded','requested':q['url'],'actual':actual,'timestamp':stamp,'replay':final,'mime':mime,'charset':charset,'format':fmt,'raw':rel,'clean':clean,'bytes':len(raw),'sha256':digest(raw)}
        save_manifest(folder,m)
        q.update(status='accepted',actual=actual,capture=stamp,format=fmt,bytes=len(raw),sha256=digest(raw),retained=False,period='historical' if stamp[:4]<='2020' else 'post-service-capture')
        reports.append({'url':q['url'],'format':fmt,'capture':stamp,'sha256':digest(raw),'bytes':len(raw)})
    def fetch_pending(limit,roots=False):
        nonlocal stop,availability_checks,availability_hits
        processed=0
        while processed<limit and not stop:
            pending=[(i,q) for i,q in state['queue'].items() if i not in run_seen and q['status'] in ('pending','retry') and eligible(q) and (not roots or q['priority']<=5) and (q['kind']=='page' or q['scope'] in verified)]
            if not pending:break
            # Give retries a bounded share without starving new discoveries.
            ident,q=min(pending,key=lambda x:(x[1]['priority']+min(x[1]['attempts'],3)*4,x[1]['attempts'],x[0]))
            run_seen.add(ident);processed+=1
            try:
                # A limited nearest-capture lookup is useful after a failed replay.
                # It does not replace full CDX enumeration. Never discard an exact
                # previously verified date or override a service rate-limit stop.
                reason=q.get('reason','').lower()
                if (q['status']=='retry' and q.get('provenance')!='user-confirmed-capture'
                    and not q.get('availabilityChecked') and availability_checks<min(6,max(1,args.budget//8))
                    and hasattr(fetch,'availability') and ('404' in reason or 'timed out' in reason)):
                    availability_checks+=1
                    try:
                        hint=fetch.availability(q['url'],q['stamp'])
                        q['availabilityChecked']=True
                        if hint:
                            availability_hits+=1
                            q['stamp']=hint;q['availabilityHint']=hint
                        else:q['availabilityHint']=None
                    except StopImport:raise
                    except Exception as e:q['availabilityError']=str(e)[:160]
                capture(q)
            except StopImport as e:
                stop=str(e)
                if q.get('attempts',0)>0 and q.get('status') in ('pending','retry'):q['attempts']-=1
            except Exception as e:
                q['reason']=str(e)[:250];q['status']='retry' if q['attempts']<3 else 'unresolved'
            print('capture',q['status'],q['url'],flush=True)
            checkpoint()
    checkpoint()
    fetch_pending(min(12,max(1,args.budget//3)),roots=True)
    if not stop and args.mode!='notice_6729':
        scopes=sorted({q['scope'] for q in state['queue'].values() if q['kind']=='page' and eligible(q)},key=lambda x:(state['index'].get(x,{}).get('attempts',0),min(q['priority'] for q in state['queue'].values() if q['scope']==x),x))
        index_count=0
        # When all recent CDX attempts fail, reserve more requests for replay.
        recent=state.get('lastIndexResult',{})
        index_budget=min(args.index_pages,2) if recent.get('attempted',0)>=2 and recent.get('succeeded',0)==0 else args.index_pages
        index_succeeded=0
        for sc in scopes:
            if index_count>=index_budget or stop:break
            old=state['index'].get(sc,{})
            if old.get('complete') or old.get('attempts',0)>=3 and old.get('error'):continue
            index_count+=1
            params={'url':sc,'matchType':'prefix','from':'2007','to':LAST_YEAR,'filter':'statuscode:200','fl':'timestamp,original,mimetype,statuscode','collapse':'urlkey','limit':str(args.index_limit),'showResumeKey':'true'}
            if old.get('cursor'):params['resumeKey']=old['cursor']
            if sc=='pandorasaga.com/':params.update(url='pandorasaga.com',matchType='domain')
            elif not sc.endswith('/'):params.update(matchType='exact')
            try:
                rows,cursor=fetch.index(params)
                if cursor and cursor==old.get('cursor'):raise ValueError('CDX cursor did not advance')
                for stamp,url,mime in rows:
                    u=original(url)
                    if not u:continue
                    kind='page' if mime in ('text/html','application/xhtml+xml','warc/revisit') else 'asset'
                    if kind=='asset' and not (mime.startswith('image/') or mime in ('text/css','application/javascript','text/javascript') or Path(urlsplit(u).path).suffix.lower() in ASSET_SUFFIXES):continue
                    if within(u,sc,kind):
                        ident=key(sc+'|'+u)
                        if ident in state['queue'] and state['queue'][ident]['status'] in ('retry','unresolved','pending'):
                            q=state['queue'][ident]
                            if q['stamp']!=stamp and q.get('provenance')!='user-confirmed-capture':q.update(stamp=stamp,status='pending',attempts=0)
                        else:queue_add(state,u,stamp,kind,sc,'cdx:'+sc,18 if kind=='page' else 9)
                state['index'][sc]={'attempts':old.get('attempts',0)+1,'cursor':cursor,'complete':not cursor,'rows':old.get('rows',0)+len(rows)}
                index_succeeded+=1
                print('CDX',sc,'rows',len(rows),'complete',not cursor,flush=True)
            except StopImport as e:
                # Preserve the global rate-limit stop. A single CDX failure must
                # not cause lost progress; the next run resumes the same cursor.
                stop=str(e)
            except Exception as e:
                state['index'][sc]={**old,'attempts':old.get('attempts',0)+1,'error':str(e)[:250]}
                print('CDX error',sc,str(e)[:150],flush=True)
            checkpoint()
        state['lastIndexResult']={'attempted':index_count,'succeeded':index_succeeded}
    if not stop:fetch_pending(args.budget)
    checkpoint()
    cleanup=[]
    if list(args.output.glob('*/manifest.json')):cleanup=recover(args.output,args.package)
    summary={'mode':args.mode,'excludedRemoved':removed,'privateRemoved':private_removed,'requests':fetch.requests,'availabilityChecks':availability_checks,'availabilityHits':availability_hits,'stop':stop,'queueBefore':initial,'queueAfter':len(state['queue']),'statusCounts':dict(Counter(q['status'] for q in state['queue'].values())),'acceptedThisRun':dict(Counter(x['format'] for x in reports)),'cleanPages':sum(x.get('pages',0) for x in cleanup),'verifiedScopes':len(verified),'cdxComplete':sum(bool(x.get('complete')) for x in state['index'].values()),'cdxChecked':len(state['index']),'cleanup':cleanup,'captures':reports,'storage':'private-retention-requested' if args.retain else 'ephemeral-source-metadata-only'}
    save(args.report,summary);print('CLOUD_RESULT',json.dumps({k:v for k,v in summary.items() if k not in ('captures','cleanup')},ensure_ascii=False),flush=True)
    return summary
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--mode',choices=MODES,default='bootstrap');p.add_argument('--url')
    for k in ('state','report','output','package'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--budget',type=int,default=45);p.add_argument('--index-pages',type=int,default=5);p.add_argument('--index-limit',type=int,default=100)
    p.add_argument('--retain',action='store_true');a=p.parse_args()
    if not 1<=a.budget<=150 or not 1<=a.index_pages<=15 or not 1<=a.index_limit<=500:p.error('invalid bounded budget')
    run(a,CloudFetcher(2.5,12,10*1024*1024,a.budget))
if __name__=='__main__':main()
