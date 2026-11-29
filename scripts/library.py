"""Build the offline site library. No remote scripts or automatic third-party requests."""
from urllib.parse import urlsplit,unquote
from viewer import links as translation_links,source as pick_source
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
    child_data=json.loads((root/'data'/'fan-child-navigation.json').read_text(encoding='utf-8'))
    child_by_id={v['id']:v for v in child_data['sites']}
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
                target,kind=pick_source(r,by_id)
                translations=translation_links(target) if target else {}
                primary=('<a class="read-primary" rel="noopener noreferrer" target="_blank" href="'+esc(translations['yandex'])+'">Попробовать перевод страницы</a>' if translations else '<span>Доступный снимок пока не подтверждён</span>')
                credit=credit_map.get(r['id'],{})
                details.append('<article><h2>'+esc(r['ru'])+'</h2><div class="read-actions">'+primary+' <a href="../translated/'+esc(r['id'])+'.html">Способы перевода</a></div><p class="meta">'+esc(r['period'])+' · '+('Получен исторический HTML' if kind=='archive-html' else 'Наличие оригинала не подтверждено')+' · Автор: '+esc(credit.get('author','не установлен'))+'</p><details><summary>Сведения и редакционная справка</summary><p lang="ja">'+esc(r['jp'])+'</p><p>'+esc(r['summary'])+'</p><p>Источник: '+esc(r['url'])+'</p></details></article>')

            grandchildren=[];pending=[]
            for item in items:
                for ch in child_by_id.get(item['id'],{}).get('pages',[]):
                    jp='<small lang="ja">'+esc(ch['originalLabel'])+'</small>'
                    snap=ch.get('capture',{})
                    if ch['status']=='snapshot-reported' and snap.get('available'):
                        u=snap['url'].replace('http://web.archive.org/','https://web.archive.org/',1)
                        tr=translation_links(u)['yandex']
                        grandchildren.append('<li><a target="_blank" rel="noopener noreferrer" href="'+esc(tr)+'">'+esc(ch['ru'])+' · '+esc(snap['timestamp'][:4])+'</a>'+jp+'</li>')
                    else:pending.append('<li>'+esc(ch['ru'])+' '+jp+'<small>Ожидает подтверждения архивного HTML</small></li>')
            if grandchildren or pending:
                sub='<article><h2>Дочерние разделы исходного сайта</h2>'
                if grandchildren:sub+='<p>Исторических снимков найдено: '+str(len(grandchildren))+'. Перейти к русскому переводу:</p><ul class="child-links">'+''.join(grandchildren)+'</ul>'
                if pending:sub+='<details><summary>Непроверенные или поздние ссылки ('+str(len(pending))+')</summary><ul class="child-links">'+''.join(pending)+'</ul></details>'
                details.append(sub+'</article>')
            style='official' if g==0 else 'wiki' if g==1 else 'forum' if g==2 else 'blog' if g==3 else 'media'
            content='<div class="reconstruction '+style+'"><p class="notice">Основное действие — открыть попытку перевода исходного сайта. Справки свёрнуты; загрузка архива и качество перевода зависят от внешних сервисов.</p><div class="source-heading"><span lang="ja">PANDORA SAGA / 日本語資料</span><h2>'+esc(name)+'</h2><p>'+str(len(items))+' карточек · '+str(rcount)+' русских конспектов</p></div><div class="source-layout"><aside><strong>Содержание</strong><ul>'+''.join('<li><a href="#s'+esc(r['id'])+'">'+esc(r['ru'])+'</a></li>' for r in items)+'</ul></aside><section>'+''.join('<div id="s'+esc(r['id'])+'">'+d+'</div>' for r,d in zip(items,details))+'</section></div>'+(details[-1] if grandchildren else '')+'</div>'
            put('sites/'+slug+'.html',page(name,content,'../'))
            cards.append('<article class="site-tile" data-group="'+str(g)+'" data-read="'+str(rcount)+'" data-captures="'+str(captures)+'" data-search="'+esc(name+' '+ ' '.join(r['ru']+' '+r['jp']+' '+r['url'] for r in items))+'"><h3><a href="sites/'+slug+'.html">'+esc(name)+'</a></h3><p>'+str(len(items))+' страниц в реестре · '+str(rcount)+' конспектов · '+str(captures)+' снимков</p><p>'+esc(items[0]['ru'])+'</p></article>')
        if cards: sections.append('<section class="site-group"><h2>'+esc(group)+'</h2><div class="site-grid">'+''.join(cards)+'</div></section>')
    intro='<p><a href="fansites.html"><strong>Официально зарегистрированные фан-сайты →</strong></a></p><p><a href="official.html"><strong>Вход на восстановленный официальный портал →</strong></a></p><p><a href="reader.html"><strong>Читать оригиналы с игровым словарём →</strong></a></p><p>Выберите сайт и нажмите «Попробовать перевод страницы». Если внешний переводчик недоступен, используйте локальный читатель и перевод браузера.</p><p class="notice">Перевод исходного сайта: в Яндекс Браузере или другом браузере с функцией перевода выберите русский язык. Доступность внешних снимков и медиа не гарантирована. Автоматический перевод и загрузка медиа некоторых исторических снимков могут быть недоступны.</p><label>Поиск сайта и материалов <input id="siteq" placeholder="Например, DeathKnight / 2ch / Wiki"></label><p id="sitecount" aria-live="polite"></p>'
    read=sum(r['status']=='read' for r in rows)
    intro='<p><strong>'+str(total)+' разделов сайтов · '+str(len(rows))+' карточек</strong></p><p>Русские редакционные справки: '+str(read)+' / '+str(len(rows))+'<br><progress value="'+str(read)+'" max="'+str(len(rows))+'"></progress></p>'+intro
    choices=''.join('<option value="'+str(i)+'">'+esc(g)+'</option>' for i,g in enumerate(GROUPS))
    controls='<div class="filters"><label>Тип сайта <select id="sitegroup"><option value="">Все</option>'+choices+'</select></label><label>Доступность <select id="siteavailability"><option value="">Все</option><option value="read">Есть редакционная справка</option><option value="capture">Есть архивный снимок</option><option value="pending">Без конспекта и снимка</option></select></label></div>'
    home=page('Библиотека японских сайтов',intro+controls+''.join(sections)+'<script src="library.js"></script>')
    put('library.html',home)
    put('index.html',home)
    return total
