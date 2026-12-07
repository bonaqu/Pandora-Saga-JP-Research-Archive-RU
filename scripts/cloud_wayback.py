"""Resumable JP-only archival crawl. Public output is metadata only."""
import argparse,csv,json,re,time,urllib.error,urllib.request
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode,quote,urlsplit,unquote,parse_qs
from import_common import *
from fetch_wayback_site import Fetcher,StopImport,save_manifest
from import_wayback import recover
ROOT=Path(__file__).resolve().parents[1]
GAME=re.compile(r'パンドラ\s*サーガ|pandora\s*saga|パンサガ|ぱんさが',re.I)
KANA=re.compile(r'[\u3041-\u3096\u30a1-\u30fa]')
LINKS=re.compile(r'相互リンク|リンク集|友達|フレンド|クラン|ギルド|掲示板|リンク|バナー|\bリンク\b|\blinks?\b|\bbbs\b',re.I)
PRIVATE_LINK=re.compile(r'メンバー(?:専用)?掲示板|メンバー専用|メンバーのみ|ギルド(?:専用|メンバー専用)掲示板|クラン(?:専用|メンバー専用)掲示板|会員専用|パスワード(?:制|保護)|members?[- ]only',re.I)
PRIVATE_HOSTS={'iktusn0124.bbs.fc2.com'}
# These two literal raster URLs occur in retained official HTML. Their names
# accidentally match the generic action filter; no capture is asserted here.
REVIEWED_STATIC_RASTERS=frozenset({'http://pandorasaga.com/img/index/regist.gif',
                                 'https://pandorasaga.com/img/index/regist.gif'})
REVIEWED_STATIC_PROVENANCE='reviewed-static:registration-image'
REVIEWED_STATIC_MODES=frozenset({'official_portal','bootstrap','all_jp_sources'})
def reviewed_static_raster(url,kind,scope,provenance):
    return (url in REVIEWED_STATIC_RASTERS and kind=='asset' and scope=='pandorasaga.com/' and
            provenance==REVIEWED_STATIC_PROVENANCE)
def reviewed_static_raster_rejection(requested,actual,fmt):
    """Describe a failed existing guard without retaining a redirect URL/body."""
    safe_format=fmt if fmt in ('image','css','font','script','svg-inert','html','unexpected-html','unexpected-text','unsupported') else 'other'
    scheme_only=(requested.startswith('http://') and actual=='https://'+requested[7:] or
                 requested.startswith('https://') and actual=='http://'+requested[8:])
    return ('reviewed static raster changed URL or payload type; format='+safe_format+
            '; same-static-path-other-scheme='+str(scheme_only).lower())
def known_private(url):
    u=urlsplit(url)
    return (u.hostname in PRIVATE_HOSTS or u.hostname=='ash.jp' and bool(re.match(r'^/~tukuyomi/cgi-bin/gate(?:/|$)',u.path))
            or u.hostname=='guild.mmo-station.com' and bool(re.match(r'^/bbs/(?:list|read)/(?:guild|member)(?:/|$)',u.path,re.I)))
PLATFORM={'wikiwiki.jp','atwiki.jp','gamerch.com','seesaawiki.jp','ameblo.jp','blog.goo.ne.jp','blog.livedoor.jp','plaza.rakuten.co.jp','jbbs.livedoor.jp','jbbs.shitaraba.net','mmo-station.com','geocities.jp','1st.geocities.jp','www.geocities.jp','kakuyomu.jp'}
OFFICIAL=['444','213','283','296','298','300','302','304','306','308','310','312','313','307','309','311','314','214','215','188','282','285','287','290','293','294']
LAST_YEAR=str(datetime.now(timezone.utc).year)
MULTITOPIC={'ja.wikipedia.org','www.onlinegamer.jp','onlinegamer.jp','www.ngbm.netgamebm.com','netgamebm.com','www.inside-games.jp','news.livedoor.com','headlock.jp','japan.gamespot.com','ms-onlinegame.com','onlinegamech.com','megalodon.jp','www.gameplanet.jp','www.gameoo.jp','chibicon.net','ash.jp'}
NO_CRAWL={'youtube.com','www.youtube.com','youtu.be','google.com','www.google.com','google.co.jp','www.google.co.jp','twitter.com','x.com','facebook.com','www.facebook.com','web.archive.org','archive.org','www.archive.org','amazon.co.jp','www.amazon.co.jp'}
MODES=['notice_6729','official_portal','fan_sites_55','guilds_and_blogs','forums_and_bbs','discover_new_jp_sites','all_jp_sources','custom','bootstrap']
OFFICIAL_SCOPE='pandorasaga.com/'
PAUSED_MODES=frozenset({'fan_sites_55','guilds_and_blogs','forums_and_bbs','discover_new_jp_sites'})

def official_url(url):
    u=urlsplit(url);h=u.hostname or ''
    return u.scheme in ('http','https') and not u.username and not u.password and (h=='pandorasaga.com' or h.endswith('.pandorasaga.com'))

def official_phase_mode(mode,custom=None):
    """The owner has paused every other site until official restoration is done."""
    if mode in PAUSED_MODES:raise ValueError('Other-site restoration is paused: finish the official Pandora Saga site first')
    if mode=='custom':
        _,url=snapshot_parts(custom if custom and '://' in custom else 'https://'+(custom or ''))
        if not url or not official_url(url):raise ValueError('custom is restricted to the official Pandora Saga site during this phase')
    return 'official_portal' if mode in ('bootstrap','all_jp_sources') else mode

def isolate_official_queue(state):
    """Keep deferred records/cursors intact, outside migrations and priorities."""
    deferred={'queue':{i:q for i,q in state['queue'].items() if q.get('scope')!=OFFICIAL_SCOPE},
              'index':{sc:v for sc,v in state['index'].items() if sc!=OFFICIAL_SCOPE},
              'verifiedScopes':[sc for sc in state['verifiedScopes'] if sc!=OFFICIAL_SCOPE]}
    state['queue']={i:q for i,q in state['queue'].items() if q.get('scope')==OFFICIAL_SCOPE}
    state['index']={sc:v for sc,v in state['index'].items() if sc==OFFICIAL_SCOPE}
    state['verifiedScopes']=[sc for sc in state['verifiedScopes'] if sc==OFFICIAL_SCOPE]
    return deferred

def official_checkpoint(state,deferred):
    assert not (set(state['queue']) & set(deferred['queue']))
    return {**state,'queue':{**deferred['queue'],**state['queue']},'index':{**deferred['index'],**state['index']},
            'verifiedScopes':deferred['verifiedScopes']+state['verifiedScopes']}

def official_dependency_allowed(q,parents,seen=None):
    if q.get('scope')!=OFFICIAL_SCOPE:return False
    if official_url(q['url']):return True
    if q.get('kind')!='asset' or not q.get('externalAsset') or Path(urlsplit(q['url']).path).suffix.lower() not in ASSET_SUFFIXES:return False
    role,_,parent_id=q.get('provenance','').partition(':')
    if role not in ('internal','css') or not re.fullmatch(r'[a-f0-9]{24}',parent_id):return False
    seen=set() if seen is None else seen
    if parent_id in seen:return False
    candidates=parents.get(parent_id,[])
    if not candidates:return False
    wanted='html' if role=='internal' else 'css'
    for parent in candidates:
        if (parent.get('status')=='accepted' and parent.get('format')==wanted and
            re.fullmatch(r'[a-f0-9]{64}',parent.get('sha256','')) and
            official_dependency_allowed(parent,parents,seen|{parent_id})):
            return True
    return False

def official_parents(state):
    parents={}
    for q in state['queue'].values():
        if q.get('scope')==OFFICIAL_SCOPE:parents.setdefault(key(q['url']),[]).append(q)
    return parents

def queue_official_capture(state,url,stamp,kind='page',provenance='latest-official-capture',priority=0):
    """Append a newer candidate without overwriting an accepted historical row."""
    temporary=fresh_state()
    if not queue_add(temporary,url,stamp,kind,OFFICIAL_SCOPE,provenance,priority):return False
    canonical,q=next(iter(temporary['queue'].items()))
    existing=[r for r in state['queue'].values() if r.get('scope')==OFFICIAL_SCOPE and r['url']==q['url'] and r['kind']==kind]
    if any(r['stamp']==stamp or r['status']=='accepted' and r.get('capture',r['stamp'])>=stamp for r in existing):return False
    ident=key(OFFICIAL_SCOPE+'|'+q['url']+'|capture:'+stamp) if existing else canonical
    if existing or provenance=='latest-official-capture':q['captureVariant']=True
    state['queue'][ident]=q
    return True

def latest_official_limit(budget,used):
    # Share the existing budget; always leave at least one request for CDX/replay.
    return max(0,min(6,budget//4,budget-used-1))

def same_official_resource(left,right):
    a,b=urlsplit(left),urlsplit(right)
    return official_url(left) and official_url(right) and (a.hostname,a.path.rstrip('/'),a.query)==(b.hostname,b.path.rstrip('/'),b.query)

def probe_latest_official(state,url,previous,fetch,index_limit,now):
    """A newest hint can be a parked domain; then enumerate earlier exact captures.

    One request per probe, with a resumable cursor and the same global budget.
    CDX's exact query is still filtered by original host, path and query.
    """
    rejected=[q['stamp'] for q in state['queue'].values() if q['url']==url and
              q.get('provenance')=='latest-official-capture' and q['status'] in ('rejected-language','rejected-topic')]
    before=min(rejected) if rejected else None
    if before and (previous.get('fallbackBefore')!=before or not previous.get('complete')):
        accepted=[q.get('capture',q['stamp']) for q in state['queue'].values() if q['url']==url and q['status']=='accepted']
        params={'url':url,'matchType':'exact','from':max(accepted,default='2007'),'to':before,
                'filter':'statuscode:200','fl':'timestamp,original,mimetype,statuscode',
                'limit':str(index_limit),'showResumeKey':'true'}
        cursor=previous.get('cursor') if previous.get('fallbackBefore')==before else None
        if cursor:params['resumeKey']=cursor
        rows,next_cursor=fetch.index(params)
        if next_cursor and next_cursor==cursor:raise ValueError('latest official CDX cursor did not advance')
        added=0
        for stamp,actual,mime in sorted(rows,reverse=True):
            if stamp<before and mime in ('text/html','application/xhtml+xml','warc/revisit') and same_official_resource(url,actual):
                added+=int(queue_official_capture(state,url,stamp))
        return ({'checkedAt':now,'retryAfter':now+(86400 if next_cursor else 7*86400),
                 'status':'earlier-candidates','fallbackBefore':before,'cursor':next_cursor,
                 'complete':not next_cursor,'rows':len(rows)},added)
    stamp=fetch.availability(url,LAST_YEAR+'1231235959')
    result={'checkedAt':now,'retryAfter':now+7*86400,'capture':stamp,'status':'candidate' if stamp else 'no-capture'}
    # Keep completed enumeration so the same rejected hint does not restart it.
    if before and previous.get('fallbackBefore')==before:
        result.update({k:previous[k] for k in ('fallbackBefore','cursor','complete','rows') if k in previous})
    return result,int(bool(stamp) and queue_official_capture(state,url,stamp))

EXACT_MIXED={'game.watch.impress.co.jp','noskill.blog113.fc2.com','walkure.seesaa.net'}
def narrowed_scope(url):
    u=urlsplit(url);h=u.hostname or '';path=u.path.rstrip('/')
    if h=='ash.jp':
        m=re.match(r'^/(~[^/]+)(?:/|$)',u.path)
        return h+'/'+m[1]+'/' if m else None
    if h=='guild.mmo-station.com':
        m=re.match(r'^/room/(\d+)(?:/|$)',u.path)
        if m:return h+'/room/'+m[1]+'/'
        guest=re.match(r'^/bbs/list/guest/(\d+)(?:/|$)',u.path)
        return h+'/bbs/list/guest/'+guest[1]+'/' if guest else None
    if h=='kakuyomu.jp':
        m=re.fullmatch(r'/works/\d+/episodes/\d+',path)
        return h+path if m else None
    if h=='blog.livedoor.jp' and re.match(r'^/(?:botnews|mmo_matome)(?:/|$)',u.path):
        return h+path+('?' + u.query if u.query else '') if '/archives/' in path else None
    if h=='plaza.rakuten.co.jp' and re.match(r'^/seiryuweb(?:/|$)',u.path):
        return h+path+('?' + u.query if u.query else '') if '/diary/' in path else None
    if h in EXACT_MIXED:
        return h+(path or '/')+('?' + u.query if u.query else '') if path or u.query else None
    return False

ZOOME_HOSTS={'zoome.jp','www.zoome.jp'}
def zoome_page_kind(url):
    u=urlsplit(url)
    if u.hostname not in ZOOME_HOSTS:return None
    if u.path=='/combine_tag_combine_list':
        for enc in ('utf-8','euc_jp'):
            try:q=parse_qs(u.query,encoding=enc,errors='strict',keep_blank_values=True,strict_parsing=True)
            except (UnicodeError,ValueError):continue
            if set(q)-{'q_tag','order','page'} or any(len(v)!=1 for v in q.values()):continue
            if not re.fullmatch(r'pandora\s*saga|パンドラ\s*サーガ|パンサガ|ぱんさが',q.get('q_tag',[''])[0],re.I):continue
            if 'order' in q and q['order'][0] not in ('1','2','3','4'):continue
            if 'page' in q and not re.fullmatch(r'[1-9]\d{0,3}',q['page'][0]):continue
            return 'tag'
    if not u.query and re.fullmatch(r'/[A-Za-z0-9_-]+/diary/\d+/?',u.path):return 'video'
    return None

def safe_scope(url):
    u=urlsplit(url);h=u.hostname or '';parts=[p for p in u.path.split('/') if p]
    if h in NO_CRAWL or excluded_source_host(h):return None
    if h in ZOOME_HOSTS:
        kind=zoome_page_kind(url)
        return h+'/' if kind=='tag' else h+u.path.rstrip('/') if kind=='video' else None
    narrow=narrowed_scope(url)
    if narrow is not False:return narrow
    if h=='wiki.livedoor.jp' and (not parts or parts[0] in ('tag_guide','staff_wiki')):return None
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
    if h in ZOOME_HOSTS and kind=='page' and not zoome_page_kind(url):return False
    if kind=='asset' and h=='wikiwiki.jp' and (u.path.startswith('/common/assets/') or u.path=='/common/user-favicon.ico'):
        return Path(u.path).suffix.lower() in ASSET_SUFFIXES
    prefix='/'+path
    if '?' in prefix:
        wanted_path,wanted_query=prefix.split('?',1)
        return u.path.rstrip('/')==wanted_path.rstrip('/') and u.query==wanted_query
    if not sc.endswith('/'):
        return u.path.rstrip('/')==prefix.rstrip('/')
    if u.path.rstrip('/')==prefix.rstrip('/') or u.path.startswith(prefix):return True
    return h in ('jbbs.livedoor.jp','jbbs.shitaraba.net') and u.path.startswith('/bbs/read.cgi/'+path)
def skip(url):
    if excluded(url) or excluded_source(url) or known_private(url):return True
    u=urlsplit(url)
    # The historical news category code is a public filter, not an account code.
    # Accept only this exact host/path and the reviewed category/page vocabulary.
    if u.hostname=='pandorasaga.com' and u.path in ('/top/information_past.action','/top/information_detail.action'):
        return not bool(official_news_route(url))
    if u.hostname=='wiki.livedoor.jp' and re.match(r'^/[^/]+/(?:e|hist|r)(?:/|$)',u.path):return True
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
def unrelated_game_asset(url):
    u=urlsplit(url)
    if u.hostname not in ('4gamer.net','www.4gamer.net'):return False
    m=re.match(r'^/games/\d+/(G\d+)(?:/|$)',u.path,re.I)
    return bool(m and m[1].upper()!='G004203')

MMOFAN_SCOPE='mmofan.blog39.fc2.com/'
SLMOON_SCOPE='slmoon.blog21.fc2.com/'
MIXED_BLOG_SCOPES={MMOFAN_SCOPE,SLMOON_SCOPE}

def mixed_blog_topic_audit(state,doc,scope,version_key):
    """Retain reviewed raw captures; quarantine reviewed off-topic hashes and prune
    only legacy discoveries from the reviewed pages, not independent seeds.
    """
    if doc.get('version')!=1 or doc.get('scope')!=scope:raise ValueError('invalid mixed blog audit')
    rejected={r['url']:r['sha256'] for r in doc['reviewedUnrelated']}
    allowed=set(doc['retainedDiscoveryUrls'])
    parents={'internal:'+key(u) for u in [doc['retainedSource'],*rejected]}
    quarantined=0;removed=0
    for ident,q in list(state['queue'].items()):
        if q['scope']!=scope:continue
        if q['status']=='accepted' and q.get('format')=='html' and q['url'] in rejected and q.get('sha256')==rejected[q['url']]:
            q.update(status='rejected-topic',reason='reviewed capture concerns another game');quarantined+=1
        elif state.get(version_key,0)<1 and q['status'] in ('pending','retry') and q.get('provenance') in parents and q['url'] not in allowed:
            del state['queue'][ident];removed+=1
    state[version_key]=1
    return {'quarantined':quarantined,'removedUnverifiedDiscoveries':removed}

def mmofan_topic_audit(state,doc):
    return mixed_blog_topic_audit(state,doc,MMOFAN_SCOPE,'mmofanAuditVersion')

def slmoon_topic_audit(state,doc):
    return mixed_blog_topic_audit(state,doc,SLMOON_SCOPE,'slmoonAuditVersion')

def slmoon_links(view,url):
    # This mixed-topic blog includes ads, general categories and unrelated tags
    # even inside articles. Keep direct FC2 visual assets and thematic page links.
    page_urls=set()
    current=urlsplit(url)
    for tag in view.find_all('a',href=True):
        target=original(tag['href'],url)
        if not target or not within(target,SLMOON_SCOPE,'page'):continue
        parsed=urlsplit(target)
        label=tag.get_text(' ',strip=True)
        if GAME.search(label) or GAME.search(unquote(parsed.query)) or (parsed.path,parsed.query)==(current.path,current.query):
            page_urls.add(target)
    for target,kind in links(view,url):
        parsed=urlsplit(target);host=parsed.hostname or ''
        if kind=='page' and target in page_urls:
            yield target,kind
        elif kind=='asset' and host.endswith('.fc2.com') and Path(parsed.path).suffix.lower() in {'.png','.jpg','.jpeg','.gif','.css','.ico','.webp','.svg','.woff','.woff2','.ttf'}:
            yield target,kind

def zoome_topic_audit(state,doc):
    if doc.get('version')!=1 or doc.get('scope')!='www.zoome.jp/':raise ValueError('invalid Zoome audit')
    rejected={r['url']:r['sha256'] for r in doc['reviewedUnrelated']}
    root=key(doc['retainedSource']);parents={root,*[key(u) for u in rejected]}
    quarantined=removed=0
    for ident,q in list(state['queue'].items()):
        if q['status']=='accepted' and q.get('format')=='html' and q['url'] in rejected and q.get('sha256')==rejected[q['url']]:
            q.update(status='rejected-topic',reason='reviewed capture is not Pandora Saga content');quarantined+=1
        elif q['status'] in ('pending','retry') and q.get('provenance','').split(':',1)[-1] in parents:
            host=urlsplit(q['url']).hostname
            allowed=(q.get('provenance','').split(':',1)[-1]==root and host in ZOOME_HOSTS and (zoome_page_kind(q['url']) if q['kind']=='page' else q['url'] in doc['retainedAssetUrls']))
            if not allowed:del state['queue'][ident];removed+=1
    # General pages cannot enter the active queue even via independent seeds.
    for ident,q in list(state['queue'].items()):
        if q['status'] in ('pending','retry') and q['kind']=='page' and urlsplit(q['url']).hostname in ZOOME_HOSTS and not zoome_page_kind(q['url']):
            del state['queue'][ident];removed+=1
    # Reuse the exact links of the already verified tag page without another replay.
    source=next((q for q in state['queue'].values() if q['url']==doc['retainedSource'] and q['status']=='accepted' and q.get('sha256')==doc.get('retainedSourceSha256')),None)
    if source:
        for u in doc.get('retainedVideoUrls',[]):
            if zoome_page_kind(u)!='video':raise ValueError('invalid Zoome video seed')
            scope=safe_scope(u);ident=key(scope+'|'+u)
            old_ids=[i for i,q in state['queue'].items() if q['url']==u and q['kind']=='page' and i!=ident and q['status'] in ('pending','retry') and q.get('provenance')=='link:'+root]
            for i in old_ids:
                q=state['queue'].pop(i)
                if ident not in state['queue']:state['queue'][ident]={**q,'scope':scope,'externalAsset':False}
            queue_add(state,u,source['capture'],provenance='link:'+root,priority=25)
    indexes=[sc for sc in state['index'] if sc.split('/',1)[0] in ZOOME_HOSTS]
    for sc in indexes:del state['index'][sc]
    return {'quarantined':quarantined,'removedUnverifiedDiscoveries':removed,'resetIndexes':len(indexes)}

def zoome_links(view,url):
    for target,kind in links(view,url):
        if urlsplit(target).hostname not in ZOOME_HOSTS:continue
        if kind=='page' and zoome_page_kind(target)=='tag':yield target,kind
        elif kind=='asset':yield target,kind

def zoome_candidates(view,url):
    if zoome_page_kind(url)!='tag':return
    for tag in view.select('.tagdetail_body a[href]'):
        target=original(tag['href'],url)
        if target and zoome_page_kind(target)=='video':yield target

def discovery_view(soup,url):
    """Use article content for discovery only; original captured HTML is untouched."""
    h=urlsplit(url).hostname or ''
    if h in ZOOME_HOSTS:
        main=soup.select_one('.tagdetail_body') if zoome_page_kind(url)=='tag' else soup.select_one('.diary_body, #diary_body, article, #main')
        if main is None:main=BeautifulSoup('<body></body>','html.parser')
    elif h in ('4gamer.net','www.4gamer.net'):
        main=soup.select_one('.maintxt')
    elif h=='game.watch.impress.co.jp':
        # Weekly multi-game reports contain one separate table per game.
        matches=[t for t in soup.find_all('table') if GAME.search(t.get_text(' ',strip=True))]
        leaf=[t for t in matches if not any(x is not t and x in t.descendants for x in matches)]
        if leaf:
            body=''.join(str(t) for t in leaf)
            main=BeautifulSoup(body,'html.parser')
        else:
            main=soup.select_one('article:not(body), #main')
    elif h=='mmofan.blog39.fc2.com':
        main=soup.select_one('#box_main')
    elif h=='slmoon.blog21.fc2.com':
        matches=[x for x in soup.select('#center .ently_outline') if any(GAME.search(t.get_text(' ',strip=True)) for t in x.select('h2.ently_title'))]
        main=BeautifulSoup(''.join(str(t) for t in matches),'html.parser')
    elif h in ('www.inside-games.jp','inside-games.jp'):
        main=soup.select_one('#article, article')
    else:return soup
    if main is None:return soup
    # Retain stylesheet/icon declarations but not global ad scripts and menus.
    head=''.join(str(t) for t in soup.find_all('link') if set(t.get('rel') or []) & {'stylesheet','icon','shortcut','apple-touch-icon'})
    title=str(soup.title) if soup.title else ''
    return BeautifulSoup('<html><head>'+title+head+'</head><body>'+str(main)+'</body></html>','html.parser')

def relevant(soup,url,verified):
    title=soup.title.get_text(' ',strip=True) if soup.title else ''
    body=(soup.body or soup).get_text(' ',strip=True)
    h=urlsplit(url).hostname or ''
    if h in ZOOME_HOSTS:
        kind=zoome_page_kind(url)
        if kind=='tag':return bool(soup.select_one('.tagdetail_body') and any(GAME.search(t.get_text(' ',strip=True)) for t in soup.select('.tagdetail_header, .tagdetail_sub_tit')))
        if kind=='video':return bool(GAME.search(title+' '+discovery_view(soup,url).get_text(' ',strip=True)))
        return False
    if h=='slmoon.blog21.fc2.com':
        return bool(GAME.search(title) and any(GAME.search(t.get_text(' ',strip=True)) for t in soup.select('#center .ently_outline h2.ently_title')))
    if h=='mmofan.blog39.fc2.com':
        main=soup.select_one('#box_main')
        return bool(GAME.search(title) and main and main.select_one('.entry_title'))
    if h in ('4gamer.net','www.4gamer.net','game.watch.impress.co.jp','www.inside-games.jp','inside-games.jp'):
        view=discovery_view(soup,url)
        content=(view.body or view).get_text(' ',strip=True)
        return bool(GAME.search(title+' '+content[:150000]))
    return bool(GAME.search(title+' '+body[:150000]) or verified or h=='pandorasaga.com' or h.endswith('.pandorasaga.com'))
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
    reviewed=requested in REVIEWED_STATIC_RASTERS and url==requested
    if (a.hostname,a.path.rstrip('/'),a.query)!=(b.hostname,b.path.rstrip('/'),b.query) or (skip(url) and not reviewed):return None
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
    # Match the literal input too: do not normalize ports/fragments or a replay
    # URL into an exception to the action filter.
    reviewed=reviewed_static_raster(url,kind,scope_hint,provenance)
    if not u or (skip(u) and not reviewed) or u in state.get('privateTargets',[]) or known_private(u) or unrelated_game_asset(u):return False
    sc=scope_hint or safe_scope(u)
    if not sc or excluded_source_host(sc.split('/',1)[0]):return False
    external=not within(u,sc,kind)
    if external and not (kind=='asset' and scope_hint and provenance.startswith(('internal:','css:')) and Path(urlsplit(u).path).suffix.lower() in ASSET_SUFFIXES):return False
    ident=key(sc+'|'+u)
    if ident in state['queue']:return False
    state['queue'][ident]={'url':u,'stamp':ts or stamp,'scope':sc,'kind':kind,'provenance':provenance,'priority':priority,'status':'pending','attempts':0,'externalAsset':external}
    return True
def reset_capture_date(q,stamp):
    q.update(stamp=stamp,status='pending',attempts=0)
    for field in ('availabilityChecked','availabilityHint','availabilityError','reason','retryAfter','networkFailures'):
        q.pop(field,None)

def service_stop_code(reason):
    match=re.match(r'^(?:(?:CDX|Availability) )?HTTP (403|429|503)(?:;|$)',str(reason))
    return int(match[1]) if match else None

def record_service_stop(state,error,now):
    """Persist a service-wide pause; respect a longer Retry-After."""
    code=service_stop_code(error)
    if code is None:return False
    until=now+(3600 if code==503 else 86400)
    cause=getattr(error,'__cause__',None)
    header=cause.headers.get('Retry-After') if isinstance(cause,urllib.error.HTTPError) and cause.headers else None
    if not header:
        _,sep,value=str(error).partition('; Retry-After=')
        header=value.strip() if sep else None
    if header:
        try:
            if re.fullmatch(r'\d{1,12}',header):until=max(until,now+int(header))
            else:
                date=parsedate_to_datetime(header)
                if date.tzinfo is None:date=date.replace(tzinfo=timezone.utc)
                until=max(until,date.timestamp())
        except (ValueError,TypeError,OverflowError,OSError):pass
    if until>=state.get('serviceRetryAfter',0):
        state.update(serviceRetryAfter=until,serviceStopCode=code)
    return True

def migrate_service_stop(state,report,checkpoint_time):
    """One-time migration of a pre-cooldown checkpoint using its Git timestamp."""
    if 'serviceRetryAfter' in state:return False
    if type(checkpoint_time) not in (int,float) or checkpoint_time<=0:return False
    return record_service_stop(state,report.get('stop',''),checkpoint_time)

def active_service_cooldown(state,now):
    until=state.get('serviceRetryAfter',0)
    if until<=now:return None
    return 'archive service cooldown (HTTP '+str(state.get('serviceStopCode','unknown'))+'); no requests before epoch '+str(until)

def transient_capture_error(reason):
    reason=str(reason).lower()
    return any(s in reason for s in ('timed out','timeout','connection refused','connection reset','temporary failure','remote end closed','network is unreachable','http error 500','http error 502','http error 504'))

def capture_retry_ready(q,now):
    return q['status'] in ('pending','retry') and q.get('retryAfter',0)<=now

def capture_failure(q,error,now):
    q['reason']=str(error)[:250]
    if transient_capture_error(error):
        failures=q.get('networkFailures',0)+1
        q.update(status='retry',networkFailures=failures,retryAfter=now+min(7*86400,86400*2**min(failures-1,3)))
    else:
        q.pop('networkFailures',None)
        q.pop('retryAfter',None)
        q['status']='retry' if q['attempts']<3 else 'unresolved'

def restore_network_retries(state):
    count=0
    for q in state['queue'].values():
        if q['status']=='unresolved' and transient_capture_error(q.get('reason','')):
            q.update(status='retry',networkFailures=max(1,q.get('networkFailures',0)))
            count+=1
    return count

def visual_asset_lane(q):
    """Prefer resources that can actually participate in the static review."""
    suffix=Path(urlsplit(q.get('url','')).path).suffix.lower()
    if suffix in ('.css','.woff','.woff2','.ttf'):return 'layout'
    if suffix in IMAGE_SUFFIXES:return 'image'
    return 'inert-or-unknown'

def visual_reference_priorities(state, rows):
    """Update existing official visual entries only; never add or revive URLs."""
    weights={}
    for row in rows:
        u=row['url'];n=row['referenceCount'];effective=row.get('priorityReferenceCount',n)
        if (urlsplit(u).hostname!='pandorasaga.com' or original(u)!=u or
            visual_asset_lane({'url':u}) not in ('layout','image') or type(n) is not int or n<1 or
            type(effective) is not int or not 0<=effective<=n or u in weights):
            raise ValueError('invalid visual priority record')
        weights[u]=effective
    matched=0;private=set(state.get('privateTargets',[]))
    for q in state['queue'].values():
        q.pop('visualReferenceCount',None)
        if (q['kind']=='asset' and q['scope']=='pandorasaga.com/' and
            q['status'] in ('pending','retry') and q['url'] not in private and weights.get(q['url'],0)>=5):
            q['visualReferenceCount']=weights[q['url']]
            matched+=1
    return matched

def fan_visual_eligible(q,private):
    url=q['url'];p=urlsplit(url);host=p.hostname or ''
    if (q['scope']=='pandorasaga.com/' or q['kind']!='asset' or q['status'] not in ('pending','retry') or
        url in private or original(url)!=url or skip(url) or unrelated_game_asset(url) or
        visual_asset_lane(q) not in ('layout','image')):return False
    # Do not award extra priority for storefront images, affiliate buttons or
    # generic game-category screenshots on mixed-topic news pages.
    if host=='images-amazon.com' or host.endswith('.images-amazon.com'):return False
    if host in ('4gamer.net','www.4gamer.net') and (p.path.startswith('/tags/') or re.search(r'affiliate|amazon',p.path,re.I)):return False
    return True

def fan_visual_reference_priorities(state, rows):
    """Apply bounded boosts only to existing exact scope+URL visual tasks."""
    weights={}
    for row in rows:
        sc=row['scope'];url=row['url'];n=row['referenceCount'];identity=(sc,url)
        effective=row.get('priorityReferenceCount',n)
        q={'scope':sc,'url':url,'kind':'asset','status':'pending'}
        if (not isinstance(sc,str) or '/' not in sc or type(n) is not int or n<2 or
            type(effective) is not int or effective not in (0,n) or
            identity in weights or not fan_visual_eligible(q,set())):
            raise ValueError('invalid fan visual priority record')
        weights[identity]=effective
    matched=0;private=set(state.get('privateTargets',[]))
    for q in state['queue'].values():
        q.pop('fanVisualReferenceCount',None)
        identity=(q['scope'],q['url'])
        if weights.get(identity,0)>=2 and fan_visual_eligible(q,private):
            q['fanVisualReferenceCount']=weights[identity];matched+=1
    return matched

def navigation_reference_priorities(state, rows):
    """Rank existing eligible official page targets only; never seed or revive."""
    weights={}
    for row in rows:
        u=row['url'];n=row['referenceCount']
        if (urlsplit(u).hostname!='pandorasaga.com' or original(u)!=u or skip(u) or
            not within(u,'pandorasaga.com/','page') or type(n) is not int or n<1 or u in weights):
            raise ValueError('invalid navigation priority record')
        weights[u]=n
    matched=0;private=set(state.get('privateTargets',[]))
    for q in state['queue'].values():
        q.pop('navigationReferenceCount',None)
        if q['kind']=='page' and q['scope']=='pandorasaga.com/' and q['status'] in ('pending','retry') and q['url'] in weights and q['url'] not in private:
            q['navigationReferenceCount']=weights[q['url']]
            matched+=1
    return matched

def fan_navigation_eligible(q,private):
    """Only exact public page targets inside their existing non-official scope."""
    sc=q['scope'];url=q['url']
    return (isinstance(sc,str) and '/' in sc and sc!='pandorasaga.com/' and
            q['kind']=='page' and q['status'] in ('pending','retry') and
            original(url)==url and url not in private and not skip(url) and
            not unrelated_game_asset(url) and within(url,sc,'page'))

def fan_navigation_reference_priorities(state, rows):
    """Give existing fan navigation targets a bounded boost, preserving retries."""
    weights={}
    for row in rows:
        sc=row['scope'];url=row['url'];n=row['referenceCount'];identity=(sc,url)
        q={'scope':sc,'url':url,'kind':'page','status':'pending'}
        if (type(n) is not int or n<2 or identity in weights or
                not fan_navigation_eligible(q,set())):
            raise ValueError('invalid fan navigation priority record')
        weights[identity]=n
    matched=0;private=set(state.get('privateTargets',[]))
    for q in state['queue'].values():
        q.pop('fanNavigationReferenceCount',None)
        identity=(q['scope'],q['url'])
        if identity in weights and fan_navigation_eligible(q,private):
            q['fanNavigationReferenceCount']=weights[identity];matched+=1
    return matched

def fan_navigation_coverage_priorities(state,rows):
    """Mark existing non-root single-page-site candidates without a score boost."""
    ranks={};scope_counts=Counter()
    for row in rows:
        if set(row)!={'scope','url','referenceCount','sourcePageCount'}:
            raise ValueError('invalid fan navigation coverage record')
        sc=row['scope'];url=row['url'];identity=(sc,url)
        q={'scope':sc,'url':url,'kind':'page','status':'pending'}
        if (type(row['referenceCount']) is not int or row['referenceCount']!=1 or
                type(row['sourcePageCount']) is not int or row['sourcePageCount']!=1 or
                identity in ranks or scope_counts[sc]>=2 or
                not fan_navigation_eligible(q,set())):
            raise ValueError('invalid fan navigation coverage record')
        ranks[identity]=scope_counts[sc];scope_counts[sc]+=1
    matched=0;private=set(state.get('privateTargets',[]))
    for q in state['queue'].values():
        q.pop('fanNavigationCoverageReferenceCount',None)
        q.pop('fanNavigationCoverageRank',None)
        identity=(q['scope'],q['url'])
        if identity in ranks and fan_navigation_eligible(q,private) and q['priority']>5:
            q['fanNavigationCoverageReferenceCount']=1
            q['fanNavigationCoverageRank']=ranks[identity];matched+=1
    return matched

def capture_order(item,page_bonus=True):
    ident,q=item
    # A bounded four-point bonus is no stronger than one prior failed attempt.
    bonus=min(4,max(q.get('visualReferenceCount',0)//5,q.get('fanVisualReferenceCount',0)//2)) if q['kind']=='asset' else min(4,max(q.get('navigationReferenceCount',0)//5,q.get('fanNavigationReferenceCount',0)//2)) if page_bonus else 0
    latest=q.get('provenance')=='latest-official-capture'
    return (q['priority']+min(q['attempts'],3)*4-bonus-int(latest),q['attempts'],-int(q['stamp']) if latest else 0,ident)

def priority_replay_limit(budget,used):
    """At most one fifth of the run (nine targets), reserve room for CDX."""
    return max(0,min(9,budget//5,budget-used-1))

def high_value_replay(q):
    return any(q.get(k,0)>0 for k in ('visualReferenceCount','fanVisualReferenceCount','navigationReferenceCount','fanNavigationReferenceCount'))

def choose_capture(pending,processed,roots=False):
    """Two page slots per asset slot; alternate official/fan pages and styles/images."""
    if not roots:
        has_pages=any(q['kind']=='page' for _,q in pending)
        has_assets=any(q['kind']=='asset' for _,q in pending)
        kind='asset' if processed%3==2 else 'page'
        lane=[(i,q) for i,q in pending if q['kind']==kind]
        if lane:pending=lane
        if all(q['kind']=='page' for _,q in pending):
            # Keep large fan-blog queues from dominating the official backlog,
            # while retaining an independent slot for non-official discoveries.
            official=(processed%3==0) if has_assets else (processed%2==0)
            preferred=[(i,q) for i,q in pending if (q.get('scope')=='pandorasaga.com/')==official]
            if preferred:pending=preferred
        if all(q['kind']=='asset' for _,q in pending):
            preferred='layout' if (processed//3 if has_pages else processed)%2==0 else 'image'
            primary=[(i,q) for i,q in pending if visual_asset_lane(q)==preferred]
            secondary=[(i,q) for i,q in pending if visual_asset_lane(q) in ('layout','image')]
            pending=primary or secondary or pending
    return min(pending,key=lambda item:capture_order(item,page_bonus=not roots))

def choose_fan_navigation_coverage(pending,chosen,attempted_scopes,roots=False):
    """Use at most two existing fan HTML slots, once per scope per run."""
    if roots or len(attempted_scopes)>=2 or chosen[1]['kind']!='page' or chosen[1]['scope']=='pandorasaga.com/':
        return chosen,False
    candidates=[(i,q) for i,q in pending if q.get('fanNavigationCoverageReferenceCount')==1
                and q['scope'] not in attempted_scopes and q['priority']>5
                and fan_navigation_eligible(q,set())]
    if not candidates:return chosen,False
    # Rank preserves the report's order within each pair, including scheme-only
    # alternatives. Neither this marker nor its rank changes capture_order.
    return min(candidates,key=lambda item:(item[1]['fanNavigationCoverageRank'],
                                          capture_order(item,page_bonus=False))),True

def pin_confirmed_capture(q,stamp):
    """Preserve verified dates even when the existing registry date matches."""
    if q['status']=='accepted':return
    if q.get('stamp')!=stamp:
        reset_capture_date(q,stamp)
    q.update(priority=min(q['priority'],3),provenance='user-confirmed-capture')

def index_retry_ready(old,now):
    return not old.get('complete') and old.get('retryAfter',0)<=now

def index_failure(old,error,now):
    """Keep cursor/rows; back off after consecutive errors, not total pages."""
    failures=old.get('consecutiveFailures',0)+1
    return {**old,'attempts':old.get('attempts',0)+1,
            'consecutiveFailures':failures,'error':str(error)[:250],
            'retryAfter':now+min(7*86400,86400*2**min(failures-1,3))}


def reviewed_late_official_links(doc):
    """Validate public static links; their source dates are only replay hints."""
    if (doc.get('version')!=1 or doc.get('status')!='source-linked-targets-not-confirmed-captures'
            or not re.fullmatch(r'[a-f0-9]{64}',doc.get('sourceReportSha256',''))
            or type(doc.get('officialRawPagesChecked')) is not int or doc['officialRawPagesChecked']<1):
        raise ValueError('invalid official source-link inventory')
    seen=set()
    for row in doc['rows']:
        if set(row)!={'url','referenceCount','lateReferenceCount','latestReferringCapture'}:
            raise ValueError('invalid official source-link row')
        url=row['url'];stamp=row['latestReferringCapture'];n=row['referenceCount'];late=row['lateReferenceCount']
        if (not isinstance(url,str) or not re.fullmatch(r'https?://pandorasaga\.com/(?:game_data|gamedata|beginner|support|community|shop)/[A-Za-z0-9_]+\.html',url)
                or url in seen or original(url)!=url or skip(url)
                or not isinstance(stamp,str) or not re.fullmatch(r'(?:2019|2020)[0-9]{10}',stamp)
                or type(n) is not int or type(late) is not int
                or not 2<=late<=n<=doc['officialRawPagesChecked']):
            raise ValueError('unsafe or inconsistent official source-link row')
        datetime.strptime(stamp,'%Y%m%d%H%M%S')
        seen.add(url)
    return doc['rows']

def seed_late_official_links(state,doc):
    """Add missing link targets without changing existing retries or accepted rows."""
    added=0
    for row in reviewed_late_official_links(doc):
        added+=queue_add(state,row['url'],row['latestReferringCapture'],'page',OFFICIAL_SCOPE,
                         'reviewed-official-source-link',7)
    return added

def official_late_link_document():
    return json.loads((ROOT/'data/official-late-link-targets.json').read_text(encoding='utf-8'))


def reviewed_official_news_links(doc):
    """Exact source-backed public news targets; never infer numeric IDs."""
    if (doc.get('version')!=1 or doc.get('status')!='source-linked-targets-not-confirmed-captures'
            or any(not re.fullmatch(r'[a-f0-9]{64}',doc.get(k,'')) for k in ('reviewSha256','sourceAuditSha256'))
            or type(doc.get('officialRawPagesChecked')) is not int or doc['officialRawPagesChecked']<1):
        raise ValueError('invalid official news link inventory')
    rows=[];seen=set()
    for group in doc['groups']:
        if set(group)!={'source','targets'}:raise ValueError('invalid news source group')
        source=group['source']
        if set(source)!={'url','capture','rawSha256'}:raise ValueError('invalid news source evidence')
        u=source['url'];stamp=source['capture']
        if (not isinstance(u,str) or not re.fullmatch(r'https?://pandorasaga\.com/[A-Za-z0-9_./?=,&]+',u)
                or original(u)!=u or skip(u) or not re.fullmatch(r'[a-f0-9]{64}',source['rawSha256'])
                or not isinstance(stamp,str) or not re.fullmatch(r'(?:200[7-9]|201[0-9]|2020)\d{10}',stamp)):
            raise ValueError('unsafe news source evidence')
        datetime.strptime(stamp,'%Y%m%d%H%M%S')
        for target in group['targets']:
            if set(target)!={'url','referenceCount'}:raise ValueError('invalid news target record')
            url=target['url'];n=target['referenceCount'];kind=official_news_route(url)
            if (not kind or original(url)!=url or skip(url) or url in seen
                    or type(n) is not int or not 1<=n<=doc['officialRawPagesChecked']):
                raise ValueError('unsafe or duplicate news target')
            seen.add(url);rows.append({'url':url,'stamp':stamp,'referenceCount':n,'newsKind':kind})
    routes={urlsplit(row['url']).path+'?'+urlsplit(row['url']).query for row in rows}
    if len(rows)!=doc['missingExactUrls'] or len(routes)!=doc['missingDistinctRoutes']:
        raise ValueError('news source inventory count mismatch')
    return rows

def seed_official_news_links(state,doc):
    # Existing accepted/retry records, cooldowns and fan queues are untouched.
    return sum(queue_add(state,row['url'],row['stamp'],'page',OFFICIAL_SCOPE,
                         'reviewed-official-news-link',6 if row['newsKind']=='list' else 9)
               for row in reviewed_official_news_links(doc))

def official_news_link_document():
    return json.loads((ROOT/'data/official-news-link-targets.json').read_text(encoding='utf-8'))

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
            if q:pin_confirmed_capture(q,stamp)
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
        seed_late_official_links(state,official_late_link_document())
        seed_official_news_links(state,official_news_link_document())
        # Ordinary asset targets: existing entries/retries, verified-JP scope,
        # capture limits, service cooldown and request budget remain in force.
        for url in sorted(REVIEWED_STATIC_RASTERS):
            queue_add(state,url,'20101128','asset','pandorasaga.com/',REVIEWED_STATIC_PROVENANCE,8)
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
                or sc in ('wiki.livedoor.jp/','www2.tbb.t-com.ne.jp/','www11.atpages.jp/','www.kyodemo.net/','guild.mmo-station.com/','guild.mmo-station.com/bbs/','ash.jp/~tukuyomi')
                or bool(re.fullmatch(r'kakuyomu\.jp/works/\d+/',sc)))
    old=state['queue'];new={};mapping={};by_parent={}
    # For broad legacy wiki scopes, only accepted or explicitly seeded accounts
    # may anchor a migrated scope. A platform footer is not a new game source.
    wiki_anchors={safe_scope(q['url']) for q in old.values()
                  if q['kind']=='page' and urlsplit(q['url']).hostname=='wiki.livedoor.jp' and
                  (q['status']=='accepted' or q.get('provenance','').startswith(('registry:','search:','custom','user-confirmed-capture')))}
    def target_for(q):
        if skip(q['url']):return None
        sc=safe_scope(q['url'])
        if q['scope']=='wiki.livedoor.jp/' and sc not in wiki_anchors:return None
        return sc
    for q in old.values():
        if q['kind']=='page' and broad(q['scope']):
            sc=target_for(q)
            if sc and not broad(sc):
                mapping.setdefault(q['scope'],set()).add(sc)
                by_parent[key(q['url'])]=sc
    moved=removed=0;verified=set(state['verifiedScopes'])
    verified={sc for sc in verified if not broad(sc)}
    for ident,q in old.items():
        sc=q['scope']
        if broad(sc):
            if q['kind']=='page':target=target_for(q)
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
def prune_unrelated_game_assets(state):
    removed=[i for i,q in state['queue'].items() if unrelated_game_asset(q['url']) or q.get('actual') and unrelated_game_asset(q['actual'])]
    for i in removed:del state['queue'][i]
    return len(removed)
def fresh_state():return {'version':1,'queue':{},'index':{},'verifiedScopes':[],'privateTargets':[]}
def save(path,obj):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)
def replay(q):
    return 'https://web.archive.org/web/'+q['stamp']+'id_/'+quote(q['url'],safe=":/?&=;%+,$!~*'()@[]")
def run(args,fetch):
    mode=official_phase_mode(args.mode,args.url)
    state=json.loads(args.state.read_text(encoding='utf-8')) if args.state.exists() else fresh_state()
    assert state['version']==1
    deferred=isolate_official_queue(state)
    previous=getattr(args,'previous_report',None)
    checkpoint_time=getattr(args,'previous_checkpoint_time',None)
    if previous and previous.is_file():
        migrate_service_stop(state,json.loads(previous.read_text(encoding='utf-8')),checkpoint_time)
    removed=prune_excluded(state)
    private_removed=prune_private(state)
    scope_migration=migrate_scopes(state)
    unrelated_removed=prune_unrelated_game_assets(state)
    # Do not stamp a fan audit as completed while its queue is deferred.
    mixed_topic_audit=slmoon_audit=zoome_audit={'paused':True,'reason':'official-site-first'}
    seed_mode(state,mode,args.url)
    recovered_network=restore_network_retries(state)
    if args.retain:
        for q in state['queue'].values():
            if q['status']=='accepted' and not q.get('retained'):q.update(status='pending',attempts=0,stamp=q.get('capture',q['stamp']),priority=min(q['priority'],2),retentionRecovery=True)
    initial=len(state['queue'])+len(deferred['queue']);verified=set(state['verifiedScopes']);reports=[]
    # Persist all modes in one queue but constrain a targeted run to its selected scopes.
    selection=fresh_state();seed_mode(selection,mode,args.url)
    selected_scopes={q['scope'] for q in selection['queue'].values()}
    parents=official_parents(state)
    if mode=='notice_6729':selected_urls={q['url'] for q in selection['queue'].values()}
    else:selected_urls=None
    def eligible(q):
        reviewed=mode in REVIEWED_STATIC_MODES and reviewed_static_raster(q['url'],q['kind'],q['scope'],q.get('provenance'))
        if (skip(q['url']) and not reviewed) or q['url'] in state.get('privateTargets',[]) or known_private(q['url']) or excluded_source_host(q['scope'].split('/',1)[0]):return False
        if not official_dependency_allowed(q,parents):return False
        if selected_urls is not None:return q['url'] in selected_urls or q['kind']=='asset' and q['scope'] in selected_scopes
        return q['scope'] in selected_scopes
    args.output.mkdir(parents=True,exist_ok=True)
    stop=active_service_cooldown(state,time.time())
    run_seen=set();run_urls=set();availability_checks=0;availability_hits=0
    coverage_attempted_scopes=set()
    def checkpoint():
        state['verifiedScopes']=sorted(verified);save(args.state,official_checkpoint(state,deferred))
    def capture(q):
        nonlocal private_removed
        q['attempts']+=1
        raw,mime,charset,final,stamp,actual=fetch.get(replay(q))
        if q.get('provenance')=='latest-official-capture' and (stamp!=q['stamp'] or not same_official_resource(q['url'],actual)):
            raise ValueError('latest official replay changed its exact capture or resource')
        if sum(x['bytes'] for x in reports)+len(raw)>64*1024*1024:raise StopImport('raw byte budget reached')
        if excluded_source(actual):raise ValueError('redirect to excluded domain')
        if unrelated_game_asset(actual):raise ValueError('redirect to unrelated game resource')
        if known_private(actual) or actual in state.get('privateTargets',[]):raise ValueError('redirect to member-only resource')
        if q.get('externalAsset'):
            if urlsplit(actual)[1:]!=urlsplit(q['url'])[1:]:raise ValueError('external asset redirected to a different resource')
        elif not within(actual,q['scope'],q['kind']):raise ValueError('redirect outside intended site')
        fmt,ext=classify(raw,mime,actual,q['kind'])
        if not ext:raise ValueError(fmt)
        if reviewed_static_raster(q['url'],q['kind'],q['scope'],q.get('provenance')) and (actual!=q['url'] or fmt!='image'):
            raise ValueError(reviewed_static_raster_rejection(q['url'],actual,fmt))
        def reject(status,reason):
            q.update(status=status,reason=reason)
            if q.get('provenance')=='latest-official-capture':
                q.update(rejectedCapture=stamp,rejectedSha256=digest(raw),rejectedBytes=len(raw))
                check=state.setdefault('officialLatestChecks',{}).setdefault(q['url'],{})
                check.update(status='rejected-candidate',retryAfter=time.time()+86400)
        if fmt=='html':
            soup,_=parse(raw,charset)
            ok,reason=language(soup)
            if not ok:reject('rejected-language',reason);return
            if not relevant(soup,actual,q['scope'] in verified):
                reject('rejected-topic','no game evidence');return
            if (q.get('captureVariant') or stamp[:4]>'2020') and not GAME.search(soup.get_text(' ',strip=True)[:150000]):
                reject('rejected-topic','newer official candidate lacks game evidence');return
            verified.add(q['scope'])
            private=state.setdefault('privateTargets',[])
            for target in private_targets(soup,actual):
                if official_url(target) and target not in private:private.append(target)
            private_removed+=prune_private(state)
            view=discovery_view(soup,actual)
            zoome=urlsplit(actual).hostname in ZOOME_HOSTS
            for u,k in (zoome_links(view,actual) if zoome else slmoon_links(view,actual) if q['scope']==SLMOON_SCOPE else links(view,actual)):
                if k=='page' and not official_url(u):continue
                queue_official_capture(state,u,stamp,k,'internal:'+key(q['url']),15 if k=='page' else 8)
            for u in (zoome_candidates(view,actual) if zoome else () if q['scope']==SLMOON_SCOPE else candidates(view,actual)):
                if official_url(u):queue_add(state,u,stamp,provenance='link:'+key(q['url']),priority=25)
        elif q['scope'] not in verified:
            q.update(status='pending',reason='wait for JP page');return
        elif fmt=='css':
            content,_=decode(raw,charset)
            for ref in css_refs(content):
                u=original(ref,actual)
                if u:queue_official_capture(state,u,stamp,'asset','css:'+key(q['url']),8)
        folder=args.output/(re.sub(r'[^a-zA-Z0-9._-]+','-',q['scope'])[:70]+'-'+key(q['scope'])[:8])
        folder.mkdir(exist_ok=True);(folder/'raw').mkdir(exist_ok=True)
        p=folder/'manifest.json'
        m=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {'version':1,'scope':q['scope'],'records':{}}
        k=key(q['url']);rel='raw/'+k+'.bin';(folder/rel).write_bytes(raw)
        clean=('pages/' if fmt=='html' else 'assets/')+k+ext if fmt in ('html','css','image','font') else None
        m['records'][q['url']]={'status':'downloaded','requested':q['url'],'actual':actual,'timestamp':stamp,'replay':final,'mime':mime,'charset':charset,'format':fmt,'raw':rel,'clean':clean,'bytes':len(raw),'sha256':digest(raw)}
        save_manifest(folder,m)
        q.update(status='accepted',actual=actual,capture=stamp,format=fmt,bytes=len(raw),sha256=digest(raw),retained=False,period='historical' if stamp[:4]<='2020' else 'post-service-capture')
        for field in ('retryAfter','networkFailures','reason','availabilityError','retentionRecovery'):q.pop(field,None)
        reports.append({'url':q['url'],'format':fmt,'capture':stamp,'sha256':digest(raw),'bytes':len(raw)})
    def fetch_pending(limit,roots=False,priority_only=False):
        nonlocal stop,availability_checks,availability_hits,parents
        processed=0
        while processed<limit and not stop:
            parents=official_parents(state)
            accepted_latest={}
            for record in state['queue'].values():
                if record['status']=='accepted':accepted_latest[record['url']]=max(accepted_latest.get(record['url'],''),record.get('capture',record['stamp']))
            ready=[(i,q) for i,q in state['queue'].items() if i not in run_seen and q['url'] not in run_urls and capture_retry_ready(q,time.time()) and eligible(q) and (not roots or q['priority']<=5) and (q['kind']=='page' or q['scope'] in verified)]
            ready=[(i,q) for i,q in ready if q.get('retentionRecovery') or accepted_latest.get(q['url'],'')<q['stamp']]
            pending=[(i,q) for i,q in ready if not priority_only or high_value_replay(q)]
            if not pending:break
            # Give retries a bounded share without starving new discoveries.
            ident,q=choose_capture(pending,processed,roots)
            # Keep the original high-value pool for lane selection: adding a
            # coverage-only page here could displace an asset or official slot.
            (ident,q),coverage=choose_fan_navigation_coverage(ready,(ident,q),coverage_attempted_scopes,roots)
            run_seen.add(ident);run_urls.add(q['url']);processed+=1
            prior_attempts=q['attempts']
            try:
                # A limited nearest-capture lookup is useful after a failed replay.
                # It does not replace full CDX enumeration. Never discard an exact
                # previously verified date or override a service rate-limit stop.
                reason=q.get('reason','').lower()
                if (q['status']=='retry' and q.get('provenance') not in ('user-confirmed-capture','latest-official-capture')
                    and not q.get('availabilityChecked') and availability_checks<min(6,max(1,args.budget//8))
                    and hasattr(fetch,'availability') and ('404' in reason or 'nonhistorical replay' in reason)):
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
                replay_requests=fetch.requests
                try:capture(q)
                finally:
                    # A budget check can stop before sending a replay. Count only
                    # real replay attempts, including a service-wide HTTP stop.
                    if coverage and fetch.requests>replay_requests:coverage_attempted_scopes.add(q['scope'])
            except StopImport as e:
                stop=str(e)
                record_service_stop(state,e,time.time())
                q['attempts']=prior_attempts
            except Exception as e:
                capture_failure(q,e,time.time())
            print('capture',q['status'],q['url'],flush=True)
            checkpoint()
        return processed
    def apply_priorities():
        priority_doc=json.loads((ROOT/'data/official-visual-priorities.json').read_text(encoding='utf-8'))
        if priority_doc.get('version') not in (1,2):raise ValueError('unsupported visual priority version')
        nav_doc=json.loads((ROOT/'data/official-navigation-priorities.json').read_text(encoding='utf-8'))
        if nav_doc.get('version')!=1:raise ValueError('unsupported navigation priority version')
        nav_rows=nav_doc['rows']
        if mode=='official_portal':
            # Keep the older priority evidence; apply late-page weights only to
            # exact verified public links and existing eligible queue records.
            weights={row['url']:row['referenceCount'] for row in nav_rows}
            for row in reviewed_late_official_links(official_late_link_document()):
                weights[row['url']]=max(weights.get(row['url'],0),row['lateReferenceCount'])
            nav_rows=[{'url':url,'referenceCount':count} for url,count in sorted(weights.items())]
        return (visual_reference_priorities(state,priority_doc['rows']),
                0,navigation_reference_priorities(state,nav_rows),0,0)
    apply_priorities()
    checkpoint()
    fetch_pending(min(12,max(1,args.budget//3)),roots=True)
    # This is normal scheduling, never a fallback after a service-wide stop.
    # Preserve the shared request budget, cooldown, verified scopes and mode.
    preindex_attempts=0
    if not stop and mode!='notice_6729':
        preindex_attempts=fetch_pending(priority_replay_limit(args.budget,fetch.requests),priority_only=True)
    latest_checks=latest_candidates=0
    if not stop and mode!='notice_6729' and hasattr(fetch,'availability'):
        checks=state.setdefault('officialLatestChecks',{})
        targets={q['url']:q for q in sorted(state['queue'].values(),key=lambda q:q['priority'],reverse=True)
                 if q['kind']=='page' and eligible(q) and official_url(q['url']) and checks.get(q['url'],{}).get('retryAfter',0)<=time.time()}
        ordered=sorted(targets,key=lambda u:(checks.get(u,{}).get('checkedAt',0),urlsplit(u).path not in ('','/','/index.action'),targets[u]['priority'],u))
        for u in ordered[:latest_official_limit(args.budget,fetch.requests)]:
            now=time.time()
            try:
                latest_checks+=1
                checks[u],added=probe_latest_official(state,u,checks.get(u,{}),fetch,args.index_limit,now)
                latest_candidates+=added
            except StopImport as e:
                stop=str(e);record_service_stop(state,e,now);break
            except Exception as e:
                checks[u]={**checks.get(u,{}),'checkedAt':now,'retryAfter':now+86400,'status':'lookup-error','reason':str(e)[:160]}
            finally:checkpoint()
    if not stop and mode!='notice_6729':
        scopes=sorted({q['scope'] for q in state['queue'].values() if q['kind']=='page' and eligible(q)},key=lambda x:(state['index'].get(x,{}).get('attempts',0),min(q['priority'] for q in state['queue'].values() if q['scope']==x),x))
        index_count=0
        # When all recent CDX attempts fail, reserve more requests for replay.
        recent=state.get('lastIndexResult',{})
        index_budget=min(args.index_pages,2) if recent.get('attempted',0)>=2 and recent.get('succeeded',0)==0 else args.index_pages
        index_succeeded=0
        for sc in scopes:
            if index_count>=index_budget or stop:break
            # The host contains hundreds of unrelated game categories; only follow
            # topic-verified article/category discovery rather than a whole-host CDX.
            if sc in MIXED_BLOG_SCOPES or sc.split('/',1)[0] in ZOOME_HOSTS:continue
            old=state['index'].get(sc,{})
            if not index_retry_ready(old,time.time()):continue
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
                        if ident in state['queue'] and state['queue'][ident]['status']=='accepted':
                            queue_official_capture(state,u,stamp,kind,'cdx:'+sc,18 if kind=='page' else 9)
                        elif ident in state['queue'] and state['queue'][ident]['status'] in ('retry','unresolved','pending'):
                            q=state['queue'][ident]
                            if stamp>q['stamp'] and q.get('provenance')!='user-confirmed-capture':reset_capture_date(q,stamp)
                            elif stamp>q['stamp']:queue_official_capture(state,u,stamp,kind,'cdx:'+sc,18 if kind=='page' else 9)
                        else:queue_add(state,u,stamp,kind,sc,'cdx:'+sc,18 if kind=='page' else 9)
                state['index'][sc]={'attempts':old.get('attempts',0)+1,'cursor':cursor,'complete':not cursor,'rows':old.get('rows',0)+len(rows)}
                index_succeeded+=1
                print('CDX',sc,'rows',len(rows),'complete',not cursor,flush=True)
            except StopImport as e:
                # Preserve the global rate-limit stop. A single CDX failure must
                # not cause lost progress; the next run resumes the same cursor.
                stop=str(e)
                record_service_stop(state,e,time.time())
            except Exception as e:
                state['index'][sc]=index_failure(old,e,time.time())
                print('CDX error',sc,str(e)[:150],flush=True)
            checkpoint()
        state['lastIndexResult']={'attempted':index_count,'succeeded':index_succeeded}
    visual_prioritized,fan_visual_prioritized,navigation_prioritized,fan_navigation_prioritized,fan_navigation_coverage_prioritized=apply_priorities()
    if not stop:fetch_pending(args.budget)
    checkpoint()
    cleanup=[]
    if list(args.output.glob('*/manifest.json')):cleanup=recover(args.output,args.package)
    persisted=official_checkpoint(state,deferred)
    summary={'mode':mode,'requestedMode':args.mode,'activeScopePolicy':'official-site-first','deferredQueueEntries':len(deferred['queue']),'activeQueueEntries':len(state['queue']),'latestOfficialChecks':latest_checks,'latestOfficialCandidates':latest_candidates,'excludedRemoved':removed,'privateRemoved':private_removed,'scopeMigration':scope_migration,'unrelatedGameRemoved':unrelated_removed,'mixedTopicAudit':mixed_topic_audit,'slmoonTopicAudit':slmoon_audit,'zoomeTopicAudit':zoome_audit,'recoveredNetworkRetries':recovered_network,'visualPrioritized':visual_prioritized,'fanVisualPrioritized':fan_visual_prioritized,'navigationPrioritized':navigation_prioritized,'requests':fetch.requests,'priorityReplayBeforeIndex':preindex_attempts,'availabilityChecks':availability_checks,'availabilityHits':availability_hits,'stop':stop,'queueBefore':initial,'queueAfter':len(persisted['queue']),'statusCounts':dict(Counter(q['status'] for q in persisted['queue'].values())),'acceptedThisRun':dict(Counter(x['format'] for x in reports)),'cleanPages':sum(x.get('pages',0) for x in cleanup),'verifiedScopes':len(persisted['verifiedScopes']),'cdxComplete':sum(bool(x.get('complete')) for x in persisted['index'].values()),'cdxChecked':len(persisted['index']),'cleanup':cleanup,'captures':reports,'storage':'private-retention-requested' if args.retain else 'ephemeral-source-metadata-only'}
    if state.get('serviceRetryAfter'):
        summary.update(serviceRetryAfter=state['serviceRetryAfter'],serviceStopCode=state.get('serviceStopCode'),serviceCooldownActive=bool(active_service_cooldown(state,time.time())))
    summary['fanNavigationPrioritized']=fan_navigation_prioritized
    summary['fanNavigationCoveragePrioritized']=fan_navigation_coverage_prioritized
    # These count reserved coverage selections. Normal queue order is unchanged
    # and can independently select a marked URL after the reserved quota is used.
    summary['fanNavigationCoverageAttempts']=len(coverage_attempted_scopes)
    summary['fanNavigationCoverageAttemptedScopes']=len(coverage_attempted_scopes)
    save(args.report,summary);print('CLOUD_RESULT',json.dumps({k:v for k,v in summary.items() if k not in ('captures','cleanup')},ensure_ascii=False),flush=True)
    return summary
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--mode',choices=MODES,default='official_portal');p.add_argument('--url')
    for k in ('state','report','output','package'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--budget',type=int,default=45);p.add_argument('--index-pages',type=int,default=5);p.add_argument('--index-limit',type=int,default=100)
    p.add_argument('--previous-report',type=Path);p.add_argument('--previous-checkpoint-time',type=float)
    p.add_argument('--retain',action='store_true');a=p.parse_args()
    if not 1<=a.budget<=150 or not 1<=a.index_pages<=15 or not 1<=a.index_limit<=500:p.error('invalid bounded budget')
    run(a,CloudFetcher(2.5,12,10*1024*1024,a.budget))
if __name__=='__main__':main()
