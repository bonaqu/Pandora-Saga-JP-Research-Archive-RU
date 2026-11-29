from urllib.parse import urlsplit
from viewer import links as translation_links
import json
from collections import defaultdict
def build_official(rows, evidence, put,page,esc,root,out):
    d=json.loads((root/'data/official-navigation.json').read_text(encoding='utf-8'))
    byid={x['id']:x for x in evidence['results']}
    official=[r for r in rows if urlsplit(r['url']).hostname in ('pandorasaga.com','www.pandorasaga.com')]
    groups=defaultdict(list)
    sections={'beginner':'Новичкам','gamedata':'Игровая энциклопедия','community':'Сообщество и медиа','support':'Помощь и правила','shop':'Исторический магазин','mypage':'Исторический личный кабинет','sp':'Турниры и специальные сайты','top':'Новости и разработка','home':'Главная'}
    survey=d.get('survey',[])
    good=sum(x['status']=='retrieved' for x in survey)
    follow=d.get('followup',[])
    recovered={x['id'] for x in survey+follow if x['status']=='retrieved'}
    unique_targets={x['id'] for x in survey+follow}
    metrics='<p>Публичные разделы последнего прохода: '+str(good)+' / '+str(len(survey))+' HTML получено<br><progress max="'+str(len(survey))+'" value="'+str(good)+'"></progress></p><p><a href="media.html">Реестр оригинальных медиа →</a> · <a href="'+esc(d['surveyRun'])+'">Журнал проверки</a></p>'
    metrics+='<p>После повторной проверки: '+str(len(recovered))+' / '+str(len(unique_targets))+' уникальных адресов получено в двух проходах. <a href="'+esc(d['followupRun'])+'">Отчёт повторной проверки</a>.</p>'
    early=d.get('early',[])
    if early:metrics+='<p>Ранние объявления и мини-сайты: '+str(sum(x['status']=='retrieved' for x in early))+' / '+str(len(early))+' HTML получено. <a href="'+esc(d['earlyRun'])+'">Отчёт</a>.</p>'
    links=''
    for r in official:
        s=byid.get(r['id'],{}).get('snapshot',{})
        u=s.get('url','').replace('http://web.archive.org/','https://web.archive.org/',1)
        tr=translation_links(u) if u and urlsplit(u).hostname=='web.archive.org' else {}
        replay=' <a target="_blank" rel="noopener noreferrer" href="'+esc(tr['yandex'])+'">Попробовать перевод</a>' if tr else ''
        section=urlsplit(r['url']).path.strip('/').split('/')[0] or 'home'
        if section not in sections:section='home'
        groups[section].append('<li><a href="translated/'+esc(r['id'])+'.html">'+esc(r['ru'])+'</a>'+replay+'<small lang="ja">'+esc(r['jp'])+'</small></li>')
    links=''.join('<details open><summary>'+esc(sections[k])+' ('+str(len(v))+')</summary><ul>'+''.join(v)+'</ul></details>' for k,v in groups.items())
    body='<div class="retro-official"><p class="notice">Неофициальная редакционная реконструкция навигации. Это не копия прежнего сайта, не действующая игра и не восстановленная Flash-анимация.</p><div class="retro-banner"><span>2008 — 2020 · 日本版</span><h2>PANDORA SAGA</h2><p>Исторический японский сайт</p></div><div class="retro-layout"><aside><h3>Разделы</h3>'+links+'</aside><section><h2>Портал игры</h2>'+metrics+'<p>Главная страница использовала Flash. На внутренних страницах архивный HTML подтвердил графическую навигацию и отдельные таблицы стилей. Ниже — самостоятельное восстановление меню по сохранившимся адресам.</p><h3>Сообщество</h3><p><a href="fansites.html"><strong>Открыть восстановленный каталог фан-сайтов →</strong></a></p><p><a href="pages/188.html">Кампания регистрации фан-сайтов</a> · <a href="pages/210.html">Правила фан-сайтов</a> · <a href="pages/211.html">Каталог фан-сайтов</a></p><h3>Игровая помощь</h3><p><a href="pages/213.html">Об игре</a> · <a href="pages/215.html">Обучение</a> · <a href="pages/216.html">Видео</a></p><h3>История и турниры</h3><p><a href="pages/217.html">Дневник разработки</a> · <a href="pages/218.html">Pandora Japan Cup</a></p><h3>Следы оригинального оформления</h3><p>Обнаружены top.swf, header.swf, main.css, other.css и графические кнопки меню. Наличие ссылки на файл не означает, что сам файл сохранился. Карта сайта 2010 года восстановлена: '+str(len(d['siteMap']))+' уникальных разделов после удаления дубликатов и якорей.</p><p><a href="official-navigation.json">Метаданные оригинального HTML (JSON)</a> · <a href="'+esc(d['run'])+'">Журнал поиска</a></p></section></div></div>'
    put('official.html',page('Официальный японский сайт — реконструкция',body))
    (out/'official-navigation.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
    return len(official)
