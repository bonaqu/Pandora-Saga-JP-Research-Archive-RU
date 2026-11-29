from urllib.parse import urlsplit
from viewer import links as translation_links
import json
def build_fans(rows,evidence,put,page,esc,root,out):
    d=json.loads((root/'data/registered-fansites.json').read_text(encoding='utf-8'))
    reg={r['id']:r for r in rows};ev={e['id']:e for e in evidence['results']}
    cards=[]
    for f in d['sites']:
        r=reg[f['id']]; snap=ev.get(f['id'],{}).get('snapshot',{})
        u=snap.get('url','').replace('http://web.archive.org/','https://web.archive.org/',1)
        p=f.get('probe',{})
        state={'retrieved':'HTML получен','no-snapshot-reported':'Снимок не найден в проверке','failed':'Снимок есть; HTML не получен','request-failed':'Ошибка запроса'}.get(p.get('status'),'Ожидает проверки')
        if 'パスワード認証' in (p.get('title') or ''):state='Закрытая страница авторизации'
        elif p.get('title')=='Wayback Machine':state='Архивная оболочка: оригинал не подтверждён'
        elif p.get('status')=='retrieved' and p.get('snapshot',{}).get('timestamp','')[:4]>'2019':state='Поздний снимок: игровой материал не подтверждён'
        links='<a href="translated/'+esc(f['id'])+'.html">Русский просмотр / способы перевода</a>'
        if u and urlsplit(u).hostname=='web.archive.org':
            translations=translation_links(u)
            if translations:links='<a class="read-primary" target="_blank" rel="noopener noreferrer" href="'+esc(translations['yandex'])+'">Проверить русский перевод</a> · '+links
        if u and urlsplit(u).hostname=='web.archive.org':links+=' · <details><summary>Технический снимок</summary><a target="_blank" rel="noopener noreferrer" href="'+esc(u)+'">Оригинал без перевода</a></details>'
        if f.get('retry'):
            links+=' · Повторных вариантов: '+str(len(f['retry']['attempts']))
        sources=' · '.join('<a target="_blank" rel="noopener noreferrer" href="'+esc(x['snapshot'])+'">'+esc(x['timestamp'][:4]+'-'+x['timestamp'][4:6]+'-'+x['timestamp'][6:8])+'</a>' for x in f['discovery'])
        cards.append('<article class="site-tile" data-search="'+esc(r['ru']+' '+f['url'])+'"><h3>'+esc(r['ru'])+'</h3><p class="meta">'+esc(f['url'])+'</p><p>'+esc(state)+'</p><p>'+links+'</p><p>Регистрация подтверждена каталогом: '+sources+'</p></article>')
    archive_links=[]
    for x in d['catalogues']:
        if x.get('status')!='retrieved':continue
        s=x.get('snapshot',{});u=s.get('url','').replace('http://web.archive.org/','https://web.archive.org/',1)
        if urlsplit(u).hostname=='web.archive.org':archive_links.append('<li><a target="_blank" rel="noopener noreferrer" href="'+esc(u)+'">'+esc(x['id'])+' · '+esc(s['timestamp'])+'</a> · '+str(x['links'])+' баннеров</li>')
    checked=sum(bool(f.get('probe')) for f in d['sites'])
    n=len(d['sites']); snapshots=sum(bool(f.get('probe',{}).get('snapshot',{}).get('available')) for f in d['sites']); html=sum(f.get('probe',{}).get('status')=='retrieved' for f in d['sites'])
    metrics=''.join('<p>'+label+' · '+str(value)+' / '+str(n)+'<br><progress value="'+str(value)+'" max="'+str(n)+'"></progress></p>' for label,value in [('Адреса проверены',checked),('Снимок заявлен',snapshots),('HTML получен (включая заглушки)',html)])
    metrics+='<p>Повторные проверки вариантов адресов: '+str(sum(bool(f.get('retry')) for f in d['sites']))+'; <a href="'+esc(d['retryRuns'][-1])+'">журнал</a>.</p>'
    body=metrics+'<p class="notice">'+esc(d['note'])+'</p><p><strong>'+str(len(d['sites']))+' зарегистрированных адресов</strong> · '+str(checked)+' проверено · <a href="'+esc(d['run'])+'">Журнал обнаружения</a> · <a href="registered-fansites.json">JSON</a></p><details><summary>Исторические страницы официального каталога</summary><ul>'+''.join(archive_links)+'</ul></details><label>Поиск <input id="siteq" placeholder="Домен или название"></label><p id="sitecount" aria-live="polite"></p><section class="site-group"><div class="site-grid">'+''.join(cards)+'</div></section><script src="library.js"></script>'
    put('fansites.html',page('Официальный каталог японских фан-сайтов',body))
    (out/'registered-fansites.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
    return len(d['sites'])
