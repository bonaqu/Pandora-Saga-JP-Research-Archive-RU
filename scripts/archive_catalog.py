"""Public navigation metadata for a locally opened review ZIP, never a mirror."""
import hashlib,json,re
from collections import Counter,defaultdict
from urllib.parse import urlsplit
from import_common import official_news_route

FIELDS={'id','title','scope','capture','status','limited','placeholders'}
STATES={'translated','no-compatible-edition','conflicting-compatible-editions'}

# Only known public official HTML routes; no login/session/query tokens or fan-post URLs.
SECTIONS={'gamedata':'Игровые данные','beginner':'Руководство новичка','community':'Сообщество','support':'Поддержка','shop':'Магазин','mypage':'Личный кабинет (справка)','top':'Новости','events':'События','home':'Главная','other':'Другие сайты'}
def official_route(url,scope='pandorasaga.com/',limited=False):
    if limited or scope!='pandorasaga.com/' or not isinstance(url,str) or len(url)>240:
        return ''
    if official_news_route(url):return url
    if not re.fullmatch(r'https?://pandorasaga\.com/[A-Za-z0-9_./?=]*',url):
        return ''
    u=urlsplit(url)
    p=u.path
    if p in ('/top/information_detail.action','/top/information_past.action'):
        return ''  # strict public news allowlist above
    elif p in ('/community/fansite_list.action','/community/screen_shot_list.action'):
        if u.query and not re.fullmatch(r'page=[0-9]{1,10}',u.query):return ''
    elif u.query or not (p in ('/','/index.action','/buy_point.action') or (re.fullmatch(r'/(?:beginner|start_guide|gamedata|game_data|community|support|shop|mypage)/[A-Za-z0-9_]+\.html',p) or re.fullmatch(r'/sp/(?:event|effect|equipment|equipment_wiki)/index\.html',p) or re.fullmatch(r'/lp_2013_08/(?:war|race|job|equip)\.html',p))):
        return ''
    return url

def section_of(route):
    if not route:return 'other'
    path=urlsplit(route).path
    if path in ('/','/index.action'):return 'home'
    if path=='/buy_point.action':return 'shop'
    if path.startswith('/sp/event/'):return 'events'
    if path.startswith('/start_guide/'):return 'beginner'
    if path.startswith(('/game_data/','/sp/effect/','/sp/equipment/','/sp/equipment_wiki/','/lp_2013_08/')):return 'gamedata'
    return path.split('/')[1]

def route_key(route):
    u=urlsplit(route)
    return u.path+('?' + u.query if u.query else '')

def title_index(source_rows):
    out=defaultdict(set)
    for row in source_rows:
        route=official_route(row.get('url'))
        title=row.get('ru')
        if route and isinstance(title,str) and title.strip():
            out[route_key(route)].add(title.strip())
    return out

def validate_catalog(data,assembly):
    if set(data)!={'version','status','reviewSha256','pages'} or data['version'] not in (1,2) or data['status']!='local-archive-catalog-only':
        raise ValueError('Invalid local archive catalog')
    if not re.fullmatch('[a-f0-9]{64}',data['reviewSha256']):
        raise ValueError('Invalid review SHA-256')
    rows=data['pages']
    if not isinstance(rows,list) or not rows:
        raise ValueError('Empty catalog')
    ids=set()
    fields=FIELDS|({'officialRoute'} if data['version']==2 else set())
    for r in rows:
        if set(r)!=fields or not re.fullmatch('[a-f0-9]{24}',r['id']) or r['id'] in ids:
            raise ValueError('Unexpected fields or ambiguous page ID')
        ids.add(r['id'])
        if any(not isinstance(r[k],str) or not r[k].strip() or len(r[k])>240 or any(ord(c)<32 for c in r[k]) for k in ('title','scope')):
            raise ValueError('Invalid catalog title or scope')
        if not re.fullmatch('[0-9]{14}',r['capture']) or r['status'] not in STATES or type(r['limited']) is not bool or type(r['placeholders']) is not int or r['placeholders']<0:
            raise ValueError('Invalid capture metadata')
        route=r.get('officialRoute','')
        if not isinstance(route,str) or (route and official_route(route,r['scope'],r['limited'])!=route):
            raise ValueError('Unsafe or nonofficial catalog route')
    stats=Counter(r['status'] for r in rows)
    review=assembly['privateReview']
    baseline=review['navigation']['archiveSha256']
    pilot=assembly.get('localStaticPilot',{})
    current_extended=pilot.get('baseReviewSha256')==baseline and data['reviewSha256']==pilot.get('reviewSha256')
    current_baseline=data['reviewSha256']==baseline
    current=current_extended or current_baseline
    if current:
        if len(rows)!=assembly['formats']['html'] or stats['translated']!=review['appliedHtml']:
            raise ValueError('Catalog count does not match review')
        expected=pilot['placeholderAfter'] if current_extended else review['visual']['placeholderImages']
        if sum(r['placeholders'] for r in rows)!=expected:
            raise ValueError('Catalog image placeholder count mismatch')
        w=review['workload']
        if sum(r['limited'] for r in rows)!=w.get('limitedTranslatedHtml',0)+w.get('limitedUntranslatedHtml',0):
            raise ValueError('Catalog limited capture count mismatch')
    return current,stats

def build_catalog(data,assembly,put,page,esc,source_rows=(),news_index=False):
    current,stats=validate_catalog(data,assembly)
    rows=sorted(data['pages'],key=lambda r:(r['scope'].lower(),r['capture'],r['id']))
    titles=title_index(source_rows)
    sections=sorted({section_of(r.get('officialRoute','')) for r in rows})
    section_options=''.join('<option value="'+esc(k)+'">'+esc(SECTIONS[k])+'</option>' for k in sections)
    scopes=sorted({r['scope'] for r in rows})
    options=''.join('<option value="'+esc(s)+'">'+esc(s)+'</option>' for s in scopes)
    body='<p><a href="index.html">← Библиотека</a> · <a href="private-review.html">Открыть архив</a></p>'
    if news_index:body+='<p><a class="read-primary" href="archive-news.html">Новости официального сайта по датам публикации</a></p>'
    body+='<p>Это указатель страниц локального архива, а не публикация их полного содержимого. После подключения личного ключа страницы открываются автоматически; ZIP нужен только в резервном режиме.</p>'
    body+='<p id="archive-catalog-version" class="meta">'+('Актуальный указатель расширенной или базовой сборки.' if current else 'Указатель предыдущей сборки: состав нового ZIP может отличаться.')+'</p>'
    body+='<p><strong>'+str(len(rows))+' HTML · '+str(stats['translated'])+' русских редакций · '+str(len(scopes))+' областей</strong></p>'
    body+='<div class="private-review-controls"><label>Название, раздел или адрес <input id="archive-catalog-search" type="search"></label><label>Сайт <select id="archive-catalog-scope"><option value="">Все сайты</option>'+options+'</select></label><label>Раздел <select id="archive-catalog-section"><option value="">Все разделы</option>'+section_options+'</select></label><label>Язык <select id="archive-catalog-language"><option value="">Все</option><option value="ru">Русские редакции</option><option value="jp">Японские исходники</option></select></label></div><p id="archive-catalog-count" role="status" aria-live="polite"></p><section id="archive-catalog-list">'
    for r in rows:
        lang='ru' if r['status']=='translated' else 'jp'
        date=r['capture']; date=date[:4]+'-'+date[4:6]+'-'+date[6:8]
        route=r.get('officialRoute','')
        section=section_of(route)
        names=titles.get(route_key(route),set()) if route else set()
        title=next(iter(names)) if len(names)==1 else r['title']
        route_meta=('<p class="meta">'+esc(SECTIONS[section])+' · '+esc(route)+'</p>') if route else ''
        body+='<article class="archive-catalog-entry" data-scope="'+esc(r['scope'])+'" data-language="'+lang+'" data-section="'+esc(section)+'"><h3>'+esc(title)+'</h3>'+route_meta+'<p class="meta">'+esc(r['scope'])+' · '+date+' · '+('Русская редакция' if lang=='ru' else 'Японский исходник')+(' · Ограниченный снимок' if r['limited'] else '')+' · Заглушек: '+str(r['placeholders'])+'</p><p><a class="read-primary" href="private-review.html#page='+r['id']+'">Открыть страницу</a></p></article>'
    body+='</section><script src="archive-catalog.js"></script>'
    put('archive-catalog.html',page('Указатель подготовленных архивных страниц',body))
    put('archive-catalog.json',json.dumps(data,ensure_ascii=False,indent=2))

# Sites with captured HTML only; discovered URLs are not usable copies.
ARCHIVE_GROUPS=('Официальный портал','Wiki, базы и гайды','Кланы и блоги','Форумы и сообщества','Игровые медиа','Другие архивы','Ограниченные снимки (не полные копии)')
SITE_NAMES={
    'pandorasaga.com/':'Официальный сайт Pandora Saga',
    'pandorasaga.blog.jp/':'Блог Pandora Saga',
    'feireng.blog.fc2.com/':'Записки Фэйрена',
    'gccs7051.blog49.fc2.com/':'Приключения Сеньора',
    'tsukivoice.blog66.fc2.com/':'Тихая луна · Tsukivoice',
    'ameblo.jp/psdk/':'DeathKnight',
    'ameblo.jp/mazka-klein/':'Блог Тиби Мацуки',
    'market2.info/':'Market2 — аукцион',
    'www.4gamer.net/games/042/G004203/':'4Gamer',
    'www.gameoo.jp/0095':'Gameoo!! JAPAN',
    'www.onlinegamer.jp/game/1000000347':'OnlineGamer',
    'www.zoome.jp/':'Zoome — видеотеги',
    'game.watch.impress.co.jp/docs/updateinfo/online/316732.html':'GAME Watch — обзор обновлений',
    'yuzuru.2ch.net/test/read.cgi/mmoqa/1303439478/':'2ch — вопросы по Pandora Saga, часть 16',
    '1st.geocities.jp/hp_peacemaker/':'Клан PeaceMaker',
    'highlander.sokushinbutsu.com/':'Клан Highlander',
    'iktusn0124.web.fc2.com/':'Клан Иккитосэн',
    'ma2dairake.web.fc2.com/':'Дом Мацудайра',
}
def archive_group(scope):
    host=scope.split('/',1)[0].lower()
    if host=='pandorasaga.com':return 0
    if host.startswith('wiki.') or host=='market2.info' or 'wikiwiki.' in host:return 1
    if any(x in host for x in ('2ch.net','5ch.net','jbbs.','shitaraba','guild.mmo-station','chibicon')):return 3
    if any(x in host for x in ('4gamer','game.watch.','gameoo','inside-games','onlinegamer','ms-onlinegame','zoome','mmofan','botnews')) or scope.startswith('blog.livedoor.jp/botnews/'):return 4
    if any(x in host for x in ('blog','ameblo','geocities','fc2.com','sokushinbutsu','ash.jp','kakuyomu')):return 2
    return 5

def site_entry_ids(scope):
    """Recognize captured home pages without publishing private post URLs.

    Archive page IDs are SHA-256(requested URL)[:24]. A candidate has no effect
    unless its exact ID exists in this catalog; no URL is fetched or invented.
    Keep HTTP and HTTPS as separate candidate identities, not redirect aliases.
    """
    try:
        parsed=urlsplit('https://'+scope)
        if (not parsed.hostname or parsed.username or parsed.password or
            parsed.port is not None or parsed.query or parsed.fragment or
            parsed.netloc!=parsed.hostname):
            return {}
    except ValueError:
        return {}
    root=scope.rstrip('/')
    candidates={root:0,root+'/':0}
    if not re.search(r'\.[A-Za-z0-9]+$',parsed.path.rstrip('/')):
        for index in ('index.html','index.htm','index.php','index.action'):
            candidates[root+'/'+index]=1
    return {hashlib.sha256((scheme+'://'+address).encode()).hexdigest()[:24]:rank
            for address,rank in candidates.items() for scheme in ('http','https')}

def reader_site_groups(catalog):
    scopes=defaultdict(list)
    for row in catalog['pages']:
        scopes[row['scope']].append(row)
    groups=defaultdict(list)
    for scope,rows in sorted(scopes.items()):
        homes=site_entry_ids(scope)
        # A retained /index.action is the real portal home. The bare root is a
        # splash page; the original site map remains the fallback entry.
        def entry_rank(x):
            route=x.get('officialRoute','')
            path=urlsplit(route).path
            if scope=='pandorasaga.com/':
                preference=0 if path=='/index.action' else 1 if path=='/support/support6_1.html' else 3 if path=='/' else 2
            else:
                preference=homes.get(x['id'],2)
            # Among usable official portal homes, the latest captured edition
            # remains the baseline even when an older one has fewer placeholders.
            quality=(-int(x['capture']),x['placeholders']) if scope=='pandorasaga.com/' and path=='/index.action' else (x['placeholders'],-int(x['capture']))
            return (x['status']!='translated',x['limited'],preference,*quality,x['id'])
        first=min(rows,key=entry_rank)
        label=SITE_NAMES.get(scope,scope.rstrip('/'))
        group=len(ARCHIVE_GROUPS)-1 if first['limited'] else archive_group(scope)
        entry=({'/index.action':'главная страница','/support/support6_1.html':'карта сайта'}.get(urlsplit(first.get('officialRoute','')).path,'') if scope=='pandorasaga.com/' else '')
        groups[group].append({'id':first['id'],'scope':scope,'name':label,'count':len(rows),'translated':sum(x['status']=='translated' for x in rows),'limited':first['limited'],'entry':entry})
    return [(label,groups[i]) for i,label in enumerate(ARCHIVE_GROUPS) if groups[i]]
