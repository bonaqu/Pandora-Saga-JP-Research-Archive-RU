"""Whole-page Russian reader links, never claim a translation succeeded without verification."""
from urllib.parse import urlsplit,urlencode
def links(url):
    p=urlsplit(url)
    if p.scheme not in ('http','https') or not p.hostname or p.username or p.password:return {}
    return {'yandex':'https://translate.yandex.ru/translate?'+urlencode({'view':'compact','url':url,'lang':'ja-ru'}),
            'google':'https://translate.google.com/translate?'+urlencode({'sl':'ja','tl':'ru','u':url})}
def source(row,archive):
    e=archive.get(row['id'],{});s=e.get('snapshot',{})
    u=s.get('url','')
    if e.get('htmlRetrieved') and s.get('available') and urlsplit(u).hostname=='web.archive.org':
        return u.replace('http://web.archive.org/','https://web.archive.org/',1),'archive-html'
    if row['status'] in ('archive','linked','located'):return '', 'not-verified'
    return row['url'],'original-unverified'
def write(row,archive,put,page,esc):
    url,mode=source(row,archive);urls=links(url) if url else {}
    buttons=('<div class="read-actions"><a class="read-primary" rel="noopener noreferrer" target="_blank" href="'+esc(urls['yandex'])+'">Смотреть весь оригинал на русском — Яндекс</a><a rel="noopener noreferrer" target="_blank" href="'+esc(urls['google'])+'">Перевод Google</a></div>') if urls else '<p class="notice">Доступная исходная страница пока не подтверждена; поиск продолжается.</p>'
    info='<p class="meta">Режим: '+esc(mode)+' · Внешний перевод выполняется при открытии; результат зависит от доступности архива, переводчика и ресурсов оформления.</p>'
    detail='<details><summary>Источник и редакционные заметки</summary><p lang="ja">'+esc(row['jp'])+'</p><p>'+esc(row['summary'])+'</p><p>Источник: '+esc(row['url'])+'</p></details>'
    if url:detail+='<details><summary>Оригинал для диагностики (японский)</summary><a rel="noopener noreferrer" target="_blank" href="'+esc(url)+'">Открыть без перевода</a></details>'
    put('translated/'+row['id']+'.html',page(row['ru']+' — русский просмотр','<p>Полная исходная страница открывается через веб-переводчик, а не заменяется кратким конспектом. Исходная структура и изображения могут сохраниться, если сервис поддерживает данный архив.</p>'+buttons+info+detail+'<p><a href="../reader.html">Дополнительный игровой словарь и перевод браузера</a></p>','../'))
    return {'id':row['id'],'url':row['url'],'selectedSource':url,'mode':mode,'translatedUrls':urls,'archiveHtmlRetrieved':mode=='archive-html'}
