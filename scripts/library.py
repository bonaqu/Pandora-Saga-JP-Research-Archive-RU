"""Build the offline site library. No remote scripts or automatic third-party requests."""
from urllib.parse import urlsplit,unquote
from collections import defaultdict,Counter
import re, json
from pathlib import Path
GROUPS=['Официальный сайт','Японские Wiki и гайды','Форумы и сообщества','Кланы и блоги','Игровые медиа','Симуляторы','Фан-арт и другие архивы']
def classify(r):
    u=urlsplit(r['url']); h=u.hostname or ''; p=unquote(u.path)
    if h in ('pandorasaga.com','www.pandorasaga.com'):return 0,'official','Официальный сайт Pandora Saga'
    if h=='seesaawiki.jp':return 3,'clan-'+p.strip('/').split('/')[1], 'Клан Chokotto-ne'
    if h=='wikiwiki.jp' and p.strip('/').split('/')[0]=='dowa':return 3,'clan-dowa','Клан DOWADOWA-DAN'
    if 'wikiwiki.jp'==h:return 1,'wiki-'+p.strip('/').split('/')[0], 'Wiki · '+p.strip('/').split('/')[0]
    if any(x in h for x in ('2ch.net','5ch.','shitaraba','jbbs.','kyodemo')):return 2,'forum-'+h,h
    if r['category']=='Симуляторы' or r['id'] in ('195','196','197','198'):return 5,'sim-'+h,h
    if any(x in h for x in ('blog','ameblo','rakuten','seesaa','exblog','kakuyomu','ash.jp')):return 3,'blog-'+h+p.split('/')[1] if h=='ameblo.jp' and '/' in p else 'blog-'+h,h+('/'+p.split('/')[1] if h=='ameblo.jp' and '/' in p else '')
    if any(x in h for x in ('4gamer','mmoinfo','netgamebm','onlinegamer','chibicon','game-layred','onlinegamech','gamespot','gameoo','gameplanet')):return 4,'media-'+h,h
    return 6,'other-'+h,h
def build_library(rows,evidence,put,page,esc,root,out,attribution):
    groups=defaultdict(list); by_id={x['id']:x for x in evidence['results']}
    for r in rows:
        g,key,name=classify(r); groups[(g,key,name)].append(r)
    sections=[]; total=0
    for g,group in enumerate(GROUPS):
        cards=[]
        for (k,key,name),items in sorted(groups.items()):
            if k!=g:continue
            slug=re.sub(r'[^a-zA-Z0-9_-]+','-',key).strip('-')
            total+=1
            rcount=sum(r['status']=='read' for r in items)
            captures=sum(bool(by_id.get(r['id'],{}).get('snapshot',{}).get('available')) for r in items)
            credit_map=attribution['bySource']
            details=[]
            for r in items:
                e=by_id.get(r['id'],{}); snap=e.get('snapshot',{})
                u=snap.get('url','').replace('http://web.archive.org/','https://web.archive.org/',1)
                archive=u if u and urlsplit(u).hostname=='web.archive.org' else ''
                live=r['url'] if r['status'] not in ('archive','linked','located') and r['category'] not in ('Архивный поиск','Фан-сайты','Официальный сайт') and g!=0 and urlsplit(r['url']).scheme in ('http','https') else ''
                original=archive or live
                links='<a href="../pages/'+esc(r['id'])+'.html">Русский конспект / статус</a>'
                if not original: original='https://web.archive.org/web/*/'+r['url']
                if original: links+=' · <a target="_blank" rel="noopener noreferrer" href="'+esc(original)+'">Открыть источник в новой вкладке</a>'
                credit=credit_map.get(r['id'],{})
                credit_html='<p class="meta">Автор: '+esc(credit.get('author','не установлен'))+' · Источник: '+esc(r['url'])+'</p>'
                details.append('<article><h2>'+esc(r['ru'])+'</h2><p class="jp" lang="ja">'+esc(r['jp'])+'</p><p>'+esc(r['summary'])+'</p><p class="meta">'+esc(r['period'])+' · '+('Конспект' if r['status']=='read' else 'Неполная редактура')+'</p>'+credit_html+'<p>'+links+'</p></article>')
            style='official' if g==0 else 'wiki' if g==1 else 'forum' if g==2 else 'blog' if g==3 else 'media'
            content='<div class="reconstruction '+style+'"><p class="notice">Редакционная реконструкция навигации. Не оригинальный дизайн и не полный перевод. Для исходного оформления откройте оригинал и включите перевод в браузере.</p><div class="source-heading"><span lang="ja">PANDORA SAGA / 日本語資料</span><h2>'+esc(name)+'</h2><p>'+str(len(items))+' карточек · '+str(rcount)+' русских конспектов</p></div><div class="source-layout"><aside><strong>Содержание</strong><ul>'+''.join('<li><a href="#s'+esc(r['id'])+'">'+esc(r['ru'])+'</a></li>' for r in items)+'</ul></aside><section>'+''.join('<div id="s'+esc(r['id'])+'">'+d+'</div>' for r,d in zip(items,details))+'</section></div></div>'
            put('sites/'+slug+'.html',page(name,content,'../'))
            cards.append('<article class="site-tile" data-group="'+str(g)+'" data-read="'+str(rcount)+'" data-captures="'+str(captures)+'" data-search="'+esc(name+' '+ ' '.join(r['ru']+' '+r['jp']+' '+r['url'] for r in items))+'"><h3><a href="sites/'+slug+'.html">'+esc(name)+'</a></h3><p>'+str(len(items))+' страниц в реестре · '+str(rcount)+' конспектов · '+str(captures)+' снимков</p><p>'+esc(items[0]['ru'])+'</p></article>')
        if cards: sections.append('<section class="site-group"><h2>'+esc(group)+'</h2><div class="site-grid">'+''.join(cards)+'</div></section>')
    intro='<p><a href="fansites.html"><strong>Официально зарегистрированные фан-сайты →</strong></a></p><p><a href="official.html"><strong>Вход на восстановленный официальный портал →</strong></a></p><p><a href="reader.html"><strong>Читать оригиналы с игровым словарём →</strong></a></p><p>Выберите японский сайт или сообщество. Каждый раздел собирает относящиеся к нему страницы; доступные оригиналы открываются отдельно, чтобы сохранить их собственное оформление и медиа.</p><p class="notice">Перевод исходного сайта: в Яндекс Браузере или другом браузере с функцией перевода выберите русский язык. Доступность внешних снимков и медиа не гарантирована. Локальные страницы — самостоятельные русские конспекты и навигация, а не зеркало чужого текста.</p><label>Поиск сайта и материалов <input id="siteq" placeholder="Например, DeathKnight / 2ch / Wiki"></label><p id="sitecount" aria-live="polite"></p>'
    read=sum(r['status']=='read' for r in rows)
    intro='<p><strong>'+str(total)+' разделов сайтов · '+str(len(rows))+' карточек</strong></p><p>Русские конспекты: '+str(read)+' / '+str(len(rows))+'<br><progress value="'+str(read)+'" max="'+str(len(rows))+'"></progress></p>'+intro
    choices=''.join('<option value="'+str(i)+'">'+esc(g)+'</option>' for i,g in enumerate(GROUPS))
    controls='<div class="filters"><label>Тип сайта <select id="sitegroup"><option value="">Все</option>'+choices+'</select></label><label>Доступность <select id="siteavailability"><option value="">Все</option><option value="read">Есть русский конспект</option><option value="capture">Есть архивный снимок</option><option value="pending">Без конспекта и снимка</option></select></label></div>'
    home=page('Библиотека японских сайтов',intro+controls+''.join(sections)+'<script src="library.js"></script>')
    put('library.html',home)
    put('index.html',home)
    return total
