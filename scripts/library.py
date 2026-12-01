"""Build the offline site library. No remote scripts or automatic third-party requests."""
from urllib.parse import urlsplit,unquote
from collections import defaultdict,Counter
import re, json
from pathlib import Path
GROUPS=['Официальный сайт','Японские Wiki и гайды','Форумы и сообщества','Кланы и блоги','Игровые медиа','Симуляторы','Фан-арт и другие архивы']
def classify(r):
    u=urlsplit(r['url']); h=u.hostname or ''; p=unquote(u.path)
    if h=='ja.wikipedia.org':return 1,'wikipedia-ja','Японская Википедия'
    if h in ('pandorasaga.com','www.pandorasaga.com'):return 0,'official','Официальный сайт Pandora Saga'
    if h=='seesaawiki.jp':return 3,'clan-'+p.strip('/').split('/')[1], 'Клан Chokotto-ne'
    if h=='wikiwiki.jp' and p.strip('/').split('/')[0]=='dowa':return 3,'clan-dowa','Клан DOWADOWA-DAN'
    if 'wikiwiki.jp'==h:return 1,'wiki-'+p.strip('/').split('/')[0], 'Wiki · '+p.strip('/').split('/')[0]
    if any(x in h for x in ('2ch.net','5ch.','shitaraba','jbbs.','kyodemo')):return 2,'forum-'+h,h
    if r['category']=='Симуляторы' or r['id'] in ('195','196','197','198'):return 5,'sim-'+h,h
    if any(x in h for x in ('blog','ameblo','rakuten','seesaa','exblog','kakuyomu','ash.jp')):return 3,'blog-'+h+p.split('/')[1] if h=='ameblo.jp' and '/' in p else 'blog-'+h,h+('/'+p.split('/')[1] if h=='ameblo.jp' and '/' in p else '')
    if any(x in h for x in ('4gamer','mmoinfo','netgamebm','onlinegamer','chibicon','game-layred','onlinegamech','gamespot','gameoo','gameplanet')):return 4,'media-'+h,h
    return 6,'other-'+h,h
def site_groups(rows):
    groups=defaultdict(list)
    for r in rows:
        groups[classify(r)].append(r)
    return groups

def slug(key):
    return re.sub(r'[^a-zA-Z0-9_-]+','-',key).strip('-')

def build_library(rows,evidence,put,page,esc,root,out,attribution,ready):
    groups=site_groups(rows)
    by_id={x['id']:x for x in evidence['results']}
    child_data=json.loads((root/'data'/'fan-child-navigation.json').read_text(encoding='utf-8'))
    child_by_id={v['id']:v for v in child_data['sites']}
    sections=[]; published=[]; total=0
    for g,group in enumerate(GROUPS):
        cards=[]; available=[]
        for (k,key,name),items in sorted(groups.items()):
            if k!=g:continue
            s=slug(key); total+=1
            rcount=sum(r['status']=='read' for r in items)
            captures=sum(bool(by_id.get(r['id'],{}).get('snapshot',{}).get('available')) for r in items)
            done=[r for r in items if r['id'] in ready]
            details=[]
            for r in items:
                rid=esc(r['id'])
                action='<a class="read-primary" href="../localized/'+rid+'.html">Открыть русскую страницу</a>' if r['id'] in ready else '<span>Локализация не опубликована</span>'
                details.append('<li>'+esc(r['ru'])+' — '+action+' · <a href="../pages/'+rid+'.html">Учёт источника</a></li>')
            children=[]
            for item in items:
                for ch in child_by_id.get(item['id'],{}).get('pages',[]):
                    children.append('<li>'+esc(ch['ru'])+' — обнаружено, не переведено</li>')
            body='<p class="notice">Это очередь восстановления, не копия оригинального сайта.</p><p>Готовых локальных страниц: '+str(len(done))+' / '+str(len(items))+' известных записей.</p><ul>'+''.join(details)+'</ul>'
            if children:body+='<details><summary>Дочерние адреса ('+str(len(children))+')</summary><ul>'+''.join(children)+'</ul></details>'
            put('sites/'+s+'.html',page(name+' — очередь',body,'../'))
            attrs=' data-group="'+str(g)+'" data-read="'+str(rcount)+'" data-captures="'+str(captures)+'" data-search="'+esc(name+' '+' '.join(r['ru']+' '+r['jp']+' '+r['url'] for r in items))+'"'
            cards.append('<article class="site-tile"'+attrs+'><h3><a href="sites/'+s+'.html">'+esc(name)+'</a></h3><p>'+str(len(done))+' локальных переводов / '+str(len(items))+' записей · '+str(captures)+' снимков</p></article>')
            if done:
                primary=[r for r in done if ready[r['id']].get('topic')!='publisher-history']
                related=[r for r in done if ready[r['id']].get('topic')=='publisher-history']
                def entries(items):
                    return '<ul>'+''.join('<li><a href="localized/'+esc(r['id'])+'.html">'+esc(r['ru'])+'</a></li>' for r in items)+'</ul>'
                available.append('<article class="site-tile"><h3>'+esc(name)+'</h3>'+(entries(primary) if primary else '')+('<details><summary>Связанные исторические статьи ('+str(len(related))+')</summary>'+entries(related)+'</details>' if related else '')+'</article>')
        if cards:sections.append('<section class="site-group"><h2>'+esc(group)+'</h2><div class="site-grid">'+''.join(cards)+'</div></section>')
        if available:published.append('<section><h2>'+esc(group)+'</h2><div class="site-grid">'+''.join(available)+'</div></section>')
    choices=''.join('<option value="'+str(i)+'">'+esc(g)+'</option>' for i,g in enumerate(GROUPS))
    controls='<label>Поиск сайта <input id="siteq"></label><p id="sitecount" aria-live="polite"></p><div class="filters"><label>Тип сайта <select id="sitegroup"><option value="">Все</option>'+choices+'</select></label><label>Материалы <select id="siteavailability"><option value="">Все</option><option value="read">Есть редакционная справка</option><option value="capture">Есть архивный снимок</option><option value="pending">Без справки и снимка</option></select></label></div>'
    tools=[('cloud-progress.html','Состояние облачного восстановления и публикации'),('official.html','Реконструкция официального портала'),('portal-audit.html','Проверка ресурсов №6729 и №3577'),('fansites.html','Фан-сайты'),('catalog.html','Прежние карточки'),('forums.html','Форумы'),('media.html','Медиа'),('experiments.html','Измерения'),('glossary.html','Словарь'),('crosswalk.html','Сверка по ID'),('fourth-jobs.html','Профессии IV ступени'),('archives.html','Снимки'),('research.html','Методика'),('rights.html','Условия использования')]
    tools_html='<details id="research-tools"><summary>Служебные материалы (не локализованные сайты)</summary><ul>'+''.join('<li><a href="'+esc(url)+'">'+esc(label)+'</a></li>' for url,label in tools)+'</ul></details>'
    put('queue.html',page('Очередь восстановления японских сайтов','<p>Обнаружено '+str(total)+' групп сайтов и '+str(len(rows))+' записей. Это исследовательский реестр, не готовые переводы.</p>'+tools_html+controls+''.join(sections)+'<script src="library.js"></script>'))
    game_count=sum(e.get('topic')!='publisher-history' for e in ready.values())
    context_count=len(ready)-game_count
    body='<p>Русские версии японских сайтов Pandora Saga. Все опубликованные страницы открываются здесь, без внешнего переводчика.</p><p><strong id="localization-count">Полных локальных страниц об игре: '+str(game_count)+'</strong> · <span id="context-count">Связанных исторических статей: '+str(context_count)+'</span></p>'
    body+='<p class="meta">Известных записей в очереди: '+str(len(rows))+'. Это не число восстановленных сайтов.</p>'
    if not published:body+='<p class="notice" id="no-localizations">Готовых полных русских страниц пока нет. Найденные адреса, архивные снимки и конспекты не выдаются за переводы.</p>'
    private_data=json.loads((root/'data'/'assembly-progress.json').read_text(encoding='utf-8'))
    private_review=private_data['privateReview']
    body+='<article><h2>Архив сохранённых сайтов</h2><p id="private-prepared-count">Подготовлено русских HTML в текущей приватной сборке: '+str(private_review['appliedHtml'])+' / '+str(private_data['formats']['html'])+'.</p><p>Выбери сайт в шапке: публичные статьи откроются сразу, личные архивные копии — автоматически после однократного подключения ключа просмотрщика. Ручная загрузка ZIP оставлена только как резервный режим.</p><p><a class="read-primary" href="private-review.html">Открыть архив сайтов</a> · <a href="archive-catalog.html">Указатель подготовленных страниц</a></p></article>'
    from archive_catalog import reader_site_groups, title_index, route_key, section_of, SECTIONS
    saved_catalog=json.loads((root/'data'/'archive-catalog.json').read_text(encoding='utf-8'))
    saved_groups=reader_site_groups(saved_catalog)
    directory='<section id="reader-directory" aria-label="Восстановленные сайты"><div class="reader-directory-heading"><h2>Исторические сайты и страницы</h2><p class="meta">Все сохранённые источники · '+str(sum(len(items) for _,items in saved_groups))+' сайтов · '+str(len(saved_catalog['pages']))+' страниц</p></div><div class="reader-directory-tabs" role="group" aria-label="Режим библиотеки"><button type="button" class="load-media" id="reader-directory-sites" aria-pressed="true">Сайты</button><button type="button" class="load-media" id="reader-directory-pages" aria-pressed="false">Все страницы</button></div><div class="reader-directory-filters"><label><span id="reader-directory-search-label">Поиск сайта</span><input id="reader-directory-search" type="search" placeholder="Название или адрес"></label><label>Категория <select id="reader-directory-group"><option value="">Все категории</option>'+''.join('<option value="'+str(i)+'">'+esc(label)+'</option>' for i,(label,_) in enumerate(saved_groups))+'</select></label><p id="reader-directory-count" class="meta" role="status" aria-live="polite"></p></div>'
    directory+='<div id="reader-directory-sites-view">'
    for i,(label,items) in enumerate(saved_groups):
        directory+='<section class="reader-directory-group" data-group="'+str(i)+'"><h3>'+esc(label)+'</h3><div class="reader-directory-grid">'
        for item in items:
            title=item['name']; scope=item['scope']; count=item['count']; ru=item['translated']
            directory+='<a class="reader-directory-item" href="private-review.html#site='+esc(item['id'])+'" data-search="'+esc(title+' '+scope)+'"><strong>'+esc(title)+'</strong><span class="reader-directory-domain">'+esc(scope)+'</span><span class="reader-directory-meta">'+str(count)+' стр. · '+str(ru)+' RU'+(' · '+str(count-ru)+' JP' if count>ru else '')+(' · Ограниченный снимок' if item['limited'] else '')+'</span><span class="reader-directory-action">Открыть сайт →</span></a>'
        directory+='</div></section>'
    directory+='</div><div id="reader-directory-pages-view" hidden>'
    known_titles=title_index(rows)
    for i,(label,items) in enumerate(saved_groups):
        names={x['scope']:x['name'] for x in items}
        pages=[r for r in saved_catalog['pages'] if r['scope'] in names]
        directory+='<section class="reader-directory-page-group" data-group="'+str(i)+'"><h3>'+esc(label)+'</h3><div class="reader-directory-page-list">'
        for r in sorted(pages,key=lambda r:(names[r['scope']],r['title'],r['id'])):
            route=r.get('officialRoute','')
            candidates=known_titles.get(route_key(route),set()) if route else set()
            title=next(iter(candidates)) if len(candidates)==1 else r['title']
            category=SECTIONS[section_of(route)] if route else ''
            stamp=r['capture']; date=stamp[6:8]+'.'+stamp[4:6]+'.'+stamp[:4]
            lang='RU' if r['status']=='translated' else 'JP · нет перевода'
            directory+='<a class="reader-directory-page" href="private-review.html#page='+esc(r['id'])+'" data-search="'+esc(title+' '+r['title']+' '+names[r['scope']]+' '+r['scope']+' '+route+' '+category)+'"><span><strong>'+esc(title)+'</strong><small>'+esc(names[r['scope']]+(' · '+category if category else ''))+'</small></span><span class="reader-directory-page-meta">'+esc(lang+' · '+date+(' · Ограниченный снимок' if r['limited'] else ''))+'</span></a>'
        directory+='</div></section>'
    directory+='</div><p id="reader-directory-empty" hidden>Ничего не найдено. Измените поиск или категорию.</p></section>'
    site_count=sum(len(items) for _,items in saved_groups)
    page_count=len(saved_catalog['pages'])
    ru_count=sum(r['status']=='translated' for r in saved_catalog['pages'])
    hero='<section class="library-hero"><div><p class="library-kicker">ЯПОНСКИЙ АРХИВ · РУССКИЕ РЕДАКЦИИ</p><h2>История Pandora Saga</h2><p>Оригинальные сохранённые сайты, гайды и новости. Выберите сайт или отдельную страницу; после подключения ключа архив открывается в браузере.</p><a class="read-primary" href="private-review.html">Открыть архив</a></div><div class="library-stats"><div><strong>'+str(site_count)+'</strong><span>сайтов и областей</span></div><div><strong>'+str(page_count)+'</strong><span>сохранённых HTML</span></div><div><strong>'+str(ru_count)+'</strong><span>русских редакций</span></div></div></section>'
    body=hero+directory+body
    body+='<section class="reader-public-editions"><h2>Страницы без ключа</h2>'+''.join(published)+'</section><p class="meta"><a href="portal-preview/index.html">Макет официального портала</a> — отдельная техническая реконструкция, не готовый перевод.</p>'
    home=page('Русские сайты Pandora Saga',body)
    put('library.html',home);put('index.html',home)
    return total
