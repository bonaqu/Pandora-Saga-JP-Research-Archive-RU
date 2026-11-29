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
                available.append('<article class="site-tile"><h3>'+esc(name)+'</h3><ul>'+''.join('<li><a href="localized/'+esc(r['id'])+'.html">'+esc(r['ru'])+'</a>'+(' <small>(история оператора)</small>' if ready[r['id']].get('topic')=='publisher-history' else '')+'</li>' for r in done)+'</ul></article>')
        if cards:sections.append('<section class="site-group"><h2>'+esc(group)+'</h2><div class="site-grid">'+''.join(cards)+'</div></section>')
        if available:published.append('<section><h2>'+esc(group)+'</h2><div class="site-grid">'+''.join(available)+'</div></section>')
    choices=''.join('<option value="'+str(i)+'">'+esc(g)+'</option>' for i,g in enumerate(GROUPS))
    controls='<label>Поиск сайта <input id="siteq"></label><p id="sitecount" aria-live="polite"></p><div class="filters"><label>Тип сайта <select id="sitegroup"><option value="">Все</option>'+choices+'</select></label><label>Материалы <select id="siteavailability"><option value="">Все</option><option value="read">Есть редакционная справка</option><option value="capture">Есть архивный снимок</option><option value="pending">Без справки и снимка</option></select></label></div>'
    put('queue.html',page('Очередь восстановления японских сайтов','<p>Обнаружено '+str(total)+' групп сайтов и '+str(len(rows))+' записей. Это исследовательский реестр, не готовые переводы.</p>'+controls+''.join(sections)+'<script src="library.js"></script>'))
    body='<p>Русские версии японских сайтов Pandora Saga. Все опубликованные страницы открываются здесь, без внешнего переводчика.</p><p><strong id="localization-count">'+str(len(ready))+' / '+str(len(rows))+' известных записей локализовано</strong></p><progress value="'+str(len(ready))+'" max="'+str(len(rows))+'"></progress>'
    if not published:body+='<p class="notice" id="no-localizations">Готовых полных русских страниц пока нет. Найденные адреса, архивные снимки и конспекты не выдаются за переводы.</p>'
    body+=''.join(published)+'<p><a href="queue.html">Очередь восстановления ('+str(total)+' групп сайтов)</a> · <a href="official.html">Реконструкция навигации официального сайта</a></p>'
    home=page('Русские сайты Pandora Saga',body)
    put('library.html',home);put('index.html',home)
    return total
