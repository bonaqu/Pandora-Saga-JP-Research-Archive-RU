from urllib.parse import urlsplit
import json
def build_official(rows, evidence, put,page,esc,root,out):
    d=json.loads((root/'data/official-navigation.json').read_text(encoding='utf-8'))
    byid={x['id']:x for x in evidence['results']}
    official=[r for r in rows if urlsplit(r['url']).hostname in ('pandorasaga.com','www.pandorasaga.com')]
    links=''
    for r in official:
        s=byid.get(r['id'],{}).get('snapshot',{})
        u=s.get('url','').replace('http://web.archive.org/','https://web.archive.org/',1)
        replay=' <a target="_blank" rel="noopener noreferrer" href="'+esc(u)+'">Снимок</a>' if u and urlsplit(u).hostname=='web.archive.org' else ''
        links+='<li><a href="pages/'+esc(r['id'])+'.html">'+esc(r['ru'])+'</a>'+replay+'<small lang="ja">'+esc(r['jp'])+'</small></li>'
    body='<div class="retro-official"><p class="notice">Неофициальная редакционная реконструкция навигации. Это не копия прежнего сайта, не действующая игра и не восстановленная Flash-анимация.</p><div class="retro-banner"><span>2008 — 2020 · 日本版</span><h2>PANDORA SAGA</h2><p>Исторический японский сайт</p></div><div class="retro-layout"><aside><h3>Разделы</h3><ul>'+links+'</ul></aside><section><h2>Портал игры</h2><p>Главная страница использовала Flash. На внутренних страницах архивный HTML подтвердил графическую навигацию и отдельные таблицы стилей. Ниже — самостоятельное восстановление меню по сохранившимся адресам.</p><h3>Сообщество</h3><p><a href="pages/188.html">Кампания регистрации фан-сайтов</a> · <a href="pages/210.html">Правила фан-сайтов</a> · <a href="pages/211.html">Каталог фан-сайтов</a></p><h3>Игровая помощь</h3><p><a href="pages/213.html">Об игре</a> · <a href="pages/215.html">Обучение</a> · <a href="pages/216.html">Видео</a></p><h3>История и турниры</h3><p><a href="pages/217.html">Дневник разработки</a> · <a href="pages/218.html">Pandora Japan Cup</a></p><h3>Следы оригинального оформления</h3><p>Обнаружены top.swf, header.swf, main.css, other.css и графические кнопки меню. Наличие ссылки на файл не означает, что сам файл сохранился.</p><p><a href="official-navigation.json">Метаданные оригинального HTML (JSON)</a> · <a href="'+esc(d['run'])+'">Журнал поиска</a></p></section></div></div>'
    put('official.html',page('Официальный японский сайт — реконструкция',body))
    (out/'official-navigation.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
    return len(official)
