from pathlib import Path
from library import build_library,site_groups, GROUPS
from localization import load as load_localizations,publish as publish_localizations
from official import build_official
from portal_preview import build_portal_preview
from cloud_progress import build_cloud_progress
from fans import build_fans
from reader import build_reader
from media import build_media
from viewer import write as make_russian_view
import csv, hashlib, html, json, shutil, zipfile
from collections import Counter
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'dist'
READY_MENU=[]
def read(name, extra):
    rows=[]
    for file in (name,extra):
        with (ROOT/'data'/file).open(encoding='utf-8-sig',newline='') as f:
            rows.extend(csv.DictReader(f))
    return rows
def esc(s): return html.escape(str(s),quote=True)
def page(title,body,depth='',extra_css=''):
    def navlink(path,label):
        return '<a href="'+depth+path+'">'+esc(label)+'</a>'
    def menu():
        sections=[]
        for label,items in READY_MENU:
            links=''.join('<a class="site-menu-entry" href="'+depth+esc(path)+'"><span>'+esc(name)+'</span><small>'+esc(note)+'</small></a>' for path,name,note in items)
            sections.append('<section class="site-menu-group"><h2>'+esc(label)+'</h2>'+links+'</section>')
        return '<details class="nav-menu site-menu" id="site-chooser"><summary>Выбрать сайт</summary><div class="nav-links site-menu-links"><div class="site-menu-search"><label>Найти сайт <input type="search" id="site-chooser-search" placeholder="Название или адрес" autocomplete="off"></label><p class="meta" id="site-chooser-count" role="status" aria-live="polite"></p></div>'+''.join(sections)+'</div></details>'
    nav='<nav aria-label="Основная навигация">'+navlink('library.html','Русские сайты')+menu()+'</nav>'
    return '<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(title)+'</title><link rel="stylesheet" href="'+depth+'style.css">'+('<link rel="stylesheet" href="'+esc(extra_css)+'">' if extra_css else '')+'<body><header>'+nav+'</header><main><h1>'+esc(title)+'</h1>'+body+'</main><footer><p>Некоммерческий фан-архив · <a href="'+depth+'credits.html">Авторы и источники</a> · <a href="'+depth+'queue.html">Служебная очередь восстановления</a></p></footer><script src="'+depth+'nav.js"></script></body></html>'

def put(path,text):
    p=OUT/path
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(text,encoding='utf-8')
def link(url):
    if urlsplit(url).scheme not in ('http','https'): raise ValueError(url)
    return '<a rel="noopener noreferrer" href="'+esc(url)+'">Японский оригинал</a>'
STATUS={'read':'Русский конспект','partial':'Частично разобрано','found':'Найдено','located':'Найдено — без разбора','indexed':'Индексировано — частичный доступ','archive':'Требует восстановления','linked':'Ссылка из оглавления'}
def main():
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir()
    rows=read('sources.csv','sources-extra.csv')
    terms=read('glossary.csv','glossary-extra.csv')
    ready=load_localizations(ROOT,rows)
    READY_MENU.clear()
    from archive_catalog import validate_catalog,reader_site_groups
    archive_status=json.loads((ROOT/'data'/'assembly-progress.json').read_text(encoding='utf-8'))
    archive_catalog=json.loads((ROOT/'data'/'archive-catalog.json').read_text(encoding='utf-8'))
    current,_=validate_catalog(archive_catalog,archive_status)
    if not current:raise ValueError('Archive catalog does not match current review')
    from publish_reader_release import publish as publish_reader_release,verify_catalog_binding
    reader_release=publish_reader_release(ROOT/'data'/'reader-release',OUT/'reader-release')
    verify_catalog_binding(reader_release,archive_catalog)
    public=[('localized/'+r['id']+'.html',r['ru'],'Публичная русская статья · без ZIP') for r in rows if r['id'] in ready]
    public.sort(key=lambda x:ready[x[0].split('/')[1].split('.')[0]].get('topic')=='publisher-history')
    if public:READY_MENU.append(('Публичные переводы',public))
    for label,items in reader_site_groups(archive_catalog):
        READY_MENU.append((label, [('private-review.html#site='+x['id'],x['name'],x['scope']+' · '+str(x['count'])+' стр. · '+str(x['translated'])+' RU'+(' / '+str(x['count']-x['translated'])+' JP' if x['count']>x['translated'] else '')+' · личный архив (по ключу)'+(' · вход: '+x['entry'] if x['entry'] else '')+(' · ограниченный снимок' if x['limited'] else '')) for x in items]))
    publish_localizations(ROOT,OUT,ready,rows,put,page,esc)
    build_portal_preview(ROOT,OUT,rows,ready,put,page,esc)
    build_cloud_progress(ROOT,ready,put,page,esc)
    shutil.copyfile(ROOT/'data'/'provisional-import-terms.json',OUT/'provisional-import-terms.json')
    from urllib.parse import unquote
    assert len({unquote(r['url']).rstrip('/') for r in rows})==len(rows), 'duplicate source URL'
    assert len({t['jp'] for t in terms})==len(terms), 'duplicate JP glossary term'
    ids=[r['id'] for r in rows]
    assert len(set(ids))==len(ids) and all(i.isdigit() for i in ids)
    assert len(rows)>=169 and len(terms)>=92
    evidence=json.loads((ROOT/'data'/'archive-evidence.json').read_text(encoding='utf-8'))
    by_archive={e['id']:e for e in evidence['results']}
    replay=json.loads((ROOT/'data'/'replay-evidence.json').read_text(encoding='utf-8'))
    replay_by_id={e['id']:e for e in replay['results'] if e['status']=='replay-retrieved'}
    attribution=json.loads((ROOT/'data'/'source-attribution.json').read_text(encoding='utf-8'))
    assert all(i in ids for i in attribution['bySource'])
    shutil.copyfile(ROOT/'data'/'source-attribution.json',OUT/'source-attribution.json')
    rights=json.loads((ROOT/'data'/'rights-evidence.json').read_text(encoding='utf-8'))
    assert all(x['sourceId'] in ids for x in rights['evidence'])
    rights_body='<p>'+esc(rights['policy'])+'</p><p>Разрешённых локальных редакций отдельных материалов: '+str(len(rights['authorizedPublicMirrors']))+'</p>'
    for x in rights['evidence']:
        rights_body+='<article><h2>'+esc(x['scope'])+'</h2><p>'+esc(x['summary'])+'</p><p><a href="pages/'+esc(x['sourceId'])+'.html">Карточка источника</a> · <a rel="noopener noreferrer" href="'+esc(x['url'])+'">Доказательство / исторический адрес</a></p></article>'
        if x.get('clauseFragment'):
            rights_body+='<p lang="ja">Краткий оригинальный фрагмент: '+esc(x['clauseFragment'])+'</p><p><a href="'+esc(x['clauseRun'])+'">Журнал проверки формулировки</a></p>'
    if rights.get('siteReviews'):
        rights_body+='<h2>Проверка прав по японским Wiki</h2><div class="scroll"><table><thead><tr><th>Сайт</th><th>Статус</th><th>Основание</th></tr></thead><tbody>'
        for review in rights['siteReviews']:
            rights_body+='<tr><td><a href="pages/'+esc(review['sourceId'])+'.html">'+esc(review['site'])+'</a></td><td>'+('Ограничено' if review['status']=='restricted' else 'Разрешение не подтверждено')+'</td><td>'+esc(review['detail'])+' · <a rel="noopener noreferrer" href="'+esc(review['url'])+'">Проверенный адрес</a></td></tr>'
        rights_body+='</tbody></table></div>'
    if rights.get('kitReview'):
        rights_body+='<p><a href="'+esc(rights['kitReview']['run'])+'">Журнал проверки ZIP и прав</a> · '+esc(rights['kitReview']['note'])+'</p>'
    if rights.get('permissionContacts'):
        rights_body+='<h2>Маршрут получения разрешений</h2><p>Запросы подготовлены, не отправлены. Разрешение не получено.</p>'
        for c in rights['permissionContacts']:
            rights_body+='<article><h3>'+esc(c['recipient'])+'</h3><p>'+esc(c['scope'])+'</p><p><a rel="noopener noreferrer" href="'+esc(c['url'])+'">Контакт</a> · <a rel="noopener noreferrer" href="'+esc(c['evidenceUrl'])+'">Основание</a></p></article>'
        rights_body+='<p><a href="permission-requests.md">Черновики запросов на японском (Markdown)</a></p>'
        shutil.copyfile(ROOT/'PERMISSION_REQUESTS.md',OUT/'permission-requests.md')
    put('rights.html',page('Права на материалы и восстановление медиа',rights_body))
    shutil.copyfile(ROOT/'data'/'rights-evidence.json',OUT/'rights-evidence.json')
    media_count=build_media(put,page,esc,ROOT,OUT,rows)
    put('credits.html',page('О проекте и источниках','<p>Некоммерческий русскоязычный фан-архив японской Pandora Saga. Исторические издатели игры: Gonzo Rosso, Rosso Index, Willoo Entertainment; конкретные подписи и авторы указываются по источникам. Неизвестное авторство не выдумывается.</p><p>'+esc(attribution['note'])+'</p><p><a href="source-attribution.json">Реестр авторства (JSON)</a> · <a href="rights.html">Исторические условия использования</a></p>'))
    official_count=build_official(rows,evidence,put,page,esc,ROOT,OUT)
    fan_count=build_fans(rows,evidence,put,page,esc,ROOT,OUT)
    site_count=build_library(rows,evidence,put,page,esc,ROOT,OUT,attribution,ready)
    shutil.copyfile(ROOT/'site'/'library.js',OUT/'library.js')
    from archive_catalog import build_catalog
    from official_news_index import render_news_index
    news_doc=json.loads((ROOT/'data'/'official-news-public-index.json').read_text(encoding='utf-8'))
    build_catalog(archive_catalog,archive_status,put,page,esc,rows,news_index=True)
    render_news_index(archive_catalog,news_doc,put,page,esc)
    shutil.copyfile(ROOT/'site'/'archive-catalog.js',OUT/'archive-catalog.js')
    baseline_sha=archive_status['privateReview']['navigation']['archiveSha256']
    pilot=archive_status.get('localStaticPilot',{})
    extended_sha=pilot.get('reviewSha256','') if pilot.get('baseReviewSha256')==baseline_sha else ''
    cloud_version=hashlib.sha256((ROOT/'site'/'reader-cloud.js').read_bytes()).hexdigest()[:16]
    review_version=hashlib.sha256((ROOT/'site'/'private-review.js').read_bytes()).hexdigest()[:16]
    shutil.copyfile(ROOT/'site'/'reader-cloud.js',OUT/'reader-cloud.js')
    site_labels={x['scope']:{**x,'group':label} for label,items in reader_site_groups(archive_catalog) for x in items}
    scope_options=''.join('<option value="'+esc(scope)+'" data-entry="'+esc(item['id'])+'" data-group="'+esc(item['group'])+'">'+esc(item['name'])+'</option>' for scope,item in site_labels.items())
    put('private-review.html',page('Архив японских сайтов Pandora Saga','<details class="reader-settings" id="reader-settings" open><summary id="reader-settings-summary">Подключение и настройки архива</summary><div class="archive-setup"><p class="reader-intro">Один раз подключите личный ключ, затем выбирайте сайт и любую сохранённую страницу. Ключ не отправляется на сервер. <a href="archive-catalog.html">Полный указатель страниц</a></p><section class="reader-cloud-panel" id="reader-cloud-panel"><h2>Открыть архив</h2><p class="meta">Сборка на сервере: '+str(reader_release['translated'])+' русских страниц из '+str(reader_release['pages'])+'. Скачивается только зашифрованная копия; открывается в браузере.</p><label for="reader-cloud-key">Выберите личный ключ просмотрщика (.pem)</label><input id="reader-cloud-key" type="file" accept=".pem,application/x-pem-file" disabled><div class="private-review-storage"><button type="button" class="load-media" id="reader-cloud-refresh" disabled>Открыть / проверить обновление</button><button type="button" class="load-media" id="reader-cloud-forget" disabled>Удалить ключ с устройства</button></div><p id="reader-cloud-status" role="status" aria-live="polite">Загружаю просмотрщик… Если сообщение не меняется, обновите страницу.</p><noscript><p>Для локальной проверки ключа и открытия архива нужен JavaScript.</p></noscript><details id="reader-cloud-diagnostics"><summary>Диагностика подключения</summary><p class="meta">Можно скопировать технический статус. Не отправляйте сам файл ключа.</p><textarea id="reader-cloud-diagnostic-text" rows="9" readonly aria-label="Диагностика подключения" style="width:100%;box-sizing:border-box"></textarea><button type="button" class="load-media" id="reader-cloud-diagnostic-copy">Копировать диагностику</button><span id="reader-cloud-diagnostic-result" role="status" aria-live="polite"></span></details><p class="meta">Ключ и зашифрованная копия сохраняются в этом браузере после проверки. Не подключайте ключ на общем устройстве.</p><label class="archive-update-option"><input id="reader-save-position" type="checkbox"> Запоминать последнюю страницу и избранное в этом браузере</label><p class="meta">Без этой настройки избранное действует только в текущей вкладке. Хранятся только идентификаторы страниц, не их содержимое.</p></section><details class="reader-manual"><summary>Резервный режим: открыть ZIP вручную</summary><p class="meta">Поддерживается ZIP с review-manifest.json; не сырой импорт и не зашифрованный CMS. Оригинальные скрипты, формы и внешние ссылки отключены. Не восстановленные ресурсы остаются заглушками.</p><div class="archive-drop" id="private-review-drop"><label for="private-review-file">Открыть или обновить архив ZIP</label> <input type="file" id="private-review-file" accept=".zip,application/zip"><span class="meta">Можно перетащить ZIP сюда. Текущая копия сохраняется до успешной проверки новой.</span></div><p id="private-review-update-status" role="status" aria-live="polite"></p><div class="private-review-storage"><button type="button" class="load-media" id="private-review-save" disabled>Сохранить на устройстве (для открытия из меню)</button><button type="button" class="load-media" id="private-review-restore" disabled>Открыть сохранённый ZIP</button><button type="button" class="load-media" id="private-review-forget" disabled>Удалить сохранённую копию</button></div><label class="archive-update-option"><input id="private-review-auto-save" type="checkbox" disabled> Автоматически заменять сохранённую копию после проверки нового ZIP</label><p class="meta">Сохранение необязательно: ZIP хранится без дополнительного шифрования в профиле браузера для этого origin и открывается при следующем посещении. На общем устройстве не сохраняйте. Очистка данных сайта удаляет копию.</p></details><p id="private-review-storage-status" class="meta" role="status" aria-live="polite">Проверяю локальное хранилище…</p><p id="private-review-status" role="status" aria-live="polite">Выберите ZIP приватного обзора</p><p id="private-review-version" class="meta" role="status" data-baseline="'+esc(baseline_sha)+'" data-extended="'+esc(extended_sha)+'"></p></div></details><div class="reader-workspace" id="reader-workspace" hidden><aside id="private-review-controls" class="reader-sidebar" aria-label="Навигация по архиву" hidden><div class="reader-sidebar-top"><h2>Сайты и страницы</h2><label>Найти страницу <input id="private-review-search" type="search" placeholder="Название или адрес"></label><div class="reader-shortcuts"><button type="button" class="reader-quiet" id="reader-resume" hidden>Продолжить чтение</button><label><input id="reader-favorites-only" type="checkbox" disabled> Только избранное</label></div><div class="reader-filter-line"><span id="reader-page-count" role="status" aria-live="polite"></span><button type="button" class="reader-quiet" id="reader-clear-filters">Сбросить</button></div><details id="reader-filters"><summary>Фильтры и поиск по тексту</summary><div class="private-review-controls"><label>Искать по сайтам <select id="private-review-scope">'+scope_options+'</select></label><label class="private-review-search-mode"><span>Искать также в тексте</span><input id="private-review-body-search" type="checkbox"></label><label>Порядок страниц <select id="reader-sort-pages"><option value="">По разделам архива</option><option value="title">По названию</option><option value="newest">Сначала новые снимки</option><option value="oldest">Сначала старые снимки</option></select></label><label>Язык <select id="private-review-language"><option value="">Все страницы</option><option value="ru">Русские редакции</option><option value="jp">Японские исходники</option></select></label><label>Оформление <select id="private-review-visual"><option value="">Все страницы</option><option value="missing">Есть заглушки или пустые CSS-ссылки</option><option value="no-reported-missing">Без зарегистрированных пропусков</option><option value="unknown">Нет статистики</option></select></label></div></details><select id="private-review-page" aria-label="Страница" hidden></select></div><nav id="reader-page-list" aria-label="Список страниц"></nav></aside><section class="reader-view" aria-label="Просмотр страницы"><div class="reader-toolbar"><div class="reader-nav-buttons"><button type="button" class="load-media" id="reader-sidebar-toggle" aria-controls="private-review-controls" aria-expanded="false" title="Показать или скрыть список страниц">☰ <span>Страницы</span></button><span id="reader-connection-state" class="reader-connection-state" role="status" aria-live="polite"></span><button type="button" class="load-media" id="private-review-back" title="Назад по истории" aria-label="Назад по истории" disabled>←</button><button type="button" class="load-media" id="private-review-forward" title="Вперёд по истории" aria-label="Вперёд по истории" disabled>→</button><button type="button" class="load-media" id="private-review-prev" title="Предыдущая страница" aria-label="Предыдущая страница" disabled>‹</button><button type="button" class="load-media" id="private-review-next" title="Следующая страница" aria-label="Следующая страница" disabled>›</button></div><div class="reader-actions"><button type="button" id="reader-favorite" class="reader-quiet" aria-label="Добавить в избранное" title="Добавить в избранное" aria-pressed="false" disabled><span aria-hidden="true">☆</span> <span class="reader-desktop-label">В избранное</span></button><details class="reader-display-menu" id="reader-display-menu"><summary aria-label="Вид и ссылка" title="Вид и ссылка"><span aria-hidden="true">⚙</span> <span class="reader-desktop-label">Вид и ссылка</span></summary><div class="reader-display-content"><button type="button" class="reader-quiet" id="reader-copy-link">Копировать ссылку</button><a id="private-review-bookmark" hidden>Ссылка на страницу</a><label class="reader-zoom-label">Масштаб <select id="reader-zoom" aria-label="Масштаб страницы"><option value="fit">По ширине</option><option value="25">25%</option><option value="50">50%</option><option value="75">75%</option><option value="90">90%</option><option value="100" selected>100%</option><option value="110">110%</option><option value="125">125%</option><option value="150">150%</option></select></label><label class="reader-width-label">Ширина списка <input id="reader-sidebar-width" type="range" min="220" max="420" step="20" value="280" aria-label="Ширина списка страниц"><output id="reader-width-value">280 px</output></label><label class="reader-toggle-option"><input id="reader-link-hints" type="checkbox"> Показать утраченные элементы</label><label class="reader-toggle-option"><input id="reader-adaptive-style" type="checkbox" checked> Адаптивные исправления вёрстки и утраченной графики</label><label class="reader-toggle-option" title="Временная нейтральная стилизация, не оригинальный дизайн"><input id="reader-reading-style" type="checkbox"> Читабельный режим</label></div></details><button type="button" class="load-media" id="private-review-focus" aria-label="Только страница" title="Только страница" aria-pressed="false"><svg aria-hidden="true" class="reader-icon" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M6 2H2v4 M10 2h4v4 M2 10v4h4 M14 10v4h-4"/></svg> <span class="reader-desktop-label">Только страница</span></button><button type="button" class="reader-quiet" id="private-review-close" aria-label="Закрыть архив" title="Закрыть архив"><span aria-hidden="true">×</span> <span class="reader-desktop-label">Закрыть</span></button></div></div><div class="reader-site-strip"><label for="reader-site-switch">Сайт</label><select id="reader-site-switch" aria-label="Переключить архивный сайт"><option value="">Выберите сайт</option></select><button type="button" class="reader-quiet" id="reader-site-home" disabled title="Открыть стартовую страницу этого сайта">Начало</button><button type="button" class="reader-quiet" id="reader-all-sites" title="Показать страницы всех сайтов">Все страницы</button></div><p id="reader-site-origin" class="reader-site-origin" hidden><span>Исходный сайт:</span> <bdi id="reader-origin-address" dir="ltr"></bdi></p><div class="reader-heading"><h2 id="reader-current-title">Выберите страницу</h2><div class="reader-page-tools"><span id="reader-section-label" class="reader-section-label"></span><span id="reader-layout-status" class="reader-layout-status" role="status"></span><button type="button" class="reader-quiet" id="reader-skip-content" hidden>К содержимому</button><button type="button" class="reader-quiet" id="reader-fit-width" hidden>Уместить по ширине</button><button type="button" class="reader-quiet" id="reader-layout-repair" hidden>Улучшить читаемость</button><details id="reader-metadata" class="reader-metadata"><summary>О странице</summary><p id="private-review-details" class="meta"></p><p id="reader-source-page" class="meta reader-source-page" hidden>Исходный адрес страницы: <bdi id="reader-source-page-url" dir="ltr"></bdi></p><p id="reader-page-info" class="meta"></p></details><button type="button" class="reader-quiet" id="reader-gallery-open" disabled>Изображения (0)</button><button type="button" class="reader-quiet" id="reader-find-toggle" aria-expanded="false" aria-controls="reader-find-panel" title="Ctrl+F">Найти в странице</button><details id="reader-outline" hidden><summary>Оглавление страницы</summary><nav id="reader-outline-list" aria-label="Заголовки страницы"></nav></details></div><nav id="reader-news-nav" class="reader-news-nav" aria-label="Навигация по сохранённым новостям" hidden><button type="button" class="reader-quiet" id="reader-news-older" title="К более старым новостям" disabled>‹ Старее</button><button type="button" class="reader-quiet" id="reader-news-newer" title="К более новым новостям" disabled>Новее ›</button><button type="button" class="reader-quiet" id="reader-news-all">Все сохранённые новости</button><span id="reader-news-date" class="meta" aria-live="polite"></span><select id="reader-news-editions" aria-label="Другие сохранённые редакции новости" hidden></select><span class="reader-news-order-note">Порядок по дате публикации; внутри дня условный. Только сохранённые новости.</span></nav><p id="reader-page-notice" role="status" aria-live="polite"></p><div id="reader-find-panel" class="reader-find-panel" hidden><input id="reader-find-input" type="search" maxlength="200" placeholder="Текст на открытой странице" aria-label="Поиск на открытой странице"><span id="reader-find-count" role="status" aria-live="polite"></span><button type="button" id="reader-find-prev" class="load-media" aria-label="Предыдущее совпадение" disabled>↑</button><button type="button" id="reader-find-next" class="load-media" aria-label="Следующее совпадение" disabled>↓</button><button type="button" id="reader-find-close" class="reader-quiet">Закрыть</button></div></div><iframe id="private-review-frame" class="local-edition" title="Приватная архивная страница" sandbox="allow-same-origin" referrerpolicy="no-referrer" hidden></iframe><section id="reader-gallery" class="reader-gallery" hidden><div class="reader-gallery-head"><div><h3>Сохранённая графика страницы</h3><p id="reader-gallery-count" class="meta"></p></div><button type="button" id="reader-gallery-close" class="reader-quiet">Закрыть галерею</button></div><div id="reader-gallery-list"></div></section><dialog id="reader-image-dialog" aria-label="Просмотр изображения"><div class="reader-gallery-head"><span id="reader-image-caption"></span><div class="reader-lightbox-actions"><button type="button" id="reader-image-prev" class="load-media" aria-label="Предыдущее изображение">←</button><span id="reader-image-counter" role="status" aria-live="polite"></span><button type="button" id="reader-image-next" class="load-media" aria-label="Следующее изображение">→</button><button type="button" id="reader-image-close" class="load-media">Закрыть</button></div></div><img id="reader-image-full" alt="Сохранённое изображение"></dialog><div id="reader-empty" class="reader-empty" hidden><h3>Ничего не найдено</h3><p>Попробуйте другой запрос или сбросьте фильтры.</p><button type="button" class="load-media" id="reader-empty-reset">Показать все страницы</button></div></section></div><p id="private-review-bookmark-status" class="meta" role="status" aria-live="polite"></p><script src="reader-cloud.js?v='+cloud_version+'"></script><script src="private-review.js?v='+review_version+'"></script>'))
    shutil.copyfile(ROOT/'site'/'private-review.js',OUT/'private-review.js')
    view_index=[]
    checks=json.loads((ROOT/'data'/'translation-provider-evidence.json').read_text(encoding='utf-8'))
    assert len(checks['probes'])==4
    body='<p>Тестировано '+str(len(checks['probes']))+' сценария, подтверждён русский перевод: '+str(sum(x['confirmedRu'] for x in checks['probes']))+'.</p><p>Экспериментальные веб-сервисы могут вернуть японскую страницу или ошибку: не считать ссылку готовой локализацией.</p><table><thead><tr><th>Источник</th><th>Переводчик</th><th>HTTP</th><th>Проверка</th></tr></thead><tbody>'+''.join('<tr><td>'+esc(x['source'])+'</td><td>'+esc(x['provider'])+'</td><td>'+esc(x['http'])+'</td><td>'+('Подтверждён' if x['confirmedRu'] else 'Не подтверждён')+'</td></tr>' for x in checks['probes'])+'</tbody></table><p><a href="'+esc(checks['run'])+'">Журнал проверки</a> · <a href="queue.html">Очередь локализации</a></p>'
    put('translation-status.html',page('Проверка полного русского перевода',body))
    shutil.copyfile(ROOT/'data'/'translation-provider-evidence.json',OUT/'translation-provider-evidence.json')
    cards=[]
    for r in rows:
        assert all(r[k] for k in ('id','jp','ru','url','summary','status','priority'))
        view_index.append(make_russian_view(r,by_archive,put,page,esc,ready))
        title=esc(r['ru'])
        status=esc(STATUS.get(r['status'],r['status']))
        item='<div class="read-actions"><a class="read-primary" href="../translated/'+esc(r['id'])+'.html">Состояние локальной русской страницы</a></div><details><summary>Редакционная справка — не полная страница</summary><p lang="ja">'+esc(r['jp'])+'</p><p>'+esc(r['summary'])+'</p></details><p class="meta">'+esc(r['period'])+' · '+status+' · приоритет '+esc(r['priority'])+'</p><p>'+('<span>Исторический адрес: '+esc(r['url'])+'</span>' if r['category'] in ('Архивный поиск','Фан-сайты','Официальный сайт') or urlsplit(r['url']).hostname in ('pandorasaga.com','www.pandorasaga.com') else link(r['url']))+' · <a rel="noopener noreferrer" href="https://web.archive.org/web/*/'+esc(r['url'])+'">Поиск снимков Wayback (не подтверждены)</a></p>'
        credit=attribution['bySource'].get(r['id'],{})
        item+='<p class="meta">Автор: '+esc(credit.get('author','не установлен'))+' · Историческая компания / источник авторства: '+esc(credit.get('publisher','не установлена'))+' · <a href="'+esc('../credits.html')+'">Об архиве</a></p>'
        e=by_archive.get(r['id'])
        if e and e['status']=='snapshot-reported':
            snap=e['snapshot']
            archive_url=snap['url'].replace('http://web.archive.org/','https://web.archive.org/',1)
            assert urlsplit(archive_url).hostname=='web.archive.org'
            stamp=snap['timestamp']
            item+='<p><a rel="noopener noreferrer" href="'+esc(archive_url)+'">Снимок Wayback '+esc(stamp[:4]+'-'+stamp[4:6]+'-'+stamp[6:8])+'</a> · '+('HTML получен; полный перевод не подтверждён.' if e.get('htmlRetrieved') else 'Метаданные подтверждены, содержимое не проверено.')+'</p>'
        if r['id'] in replay_by_id:
            found=replay_by_id[r['id']]
            item+='<p>Replay: HTTP '+esc(found['http'])+' · '+esc(found['bytes'])+' байт HTML · '+esc(found['title'])+' · <a href="'+esc('../replays.html')+'">Отчёт</a></p>'
        put('pages/'+r['id']+'.html',page(r['ru'],item+'<p>Исторические наблюдения не подтверждают механику OS автоматически.</p>','../'))
        cards.append('<article data-category="'+esc(r['category'])+'" data-status="'+esc(r['status'])+'" data-priority="'+esc(r['priority'])+'"><h2><a href="pages/'+r['id']+'.html">'+title+'</a></h2>'+item.replace('href="../replays.html"','href="replays.html"').replace('href="../credits.html"','href="credits.html"').replace('href="../translated/','href="translated/')+'</article>')
    put('view-index.json',json.dumps(view_index,ensure_ascii=False,indent=2))
    archive_rows=''
    followups=''.join(' · <a href="'+esc(u)+'">Дополнительная проверка</a>' for u in evidence.get('followupRuns',[]))
    for e in evidence['results']:
        snapshot=e.get('snapshot',{})
        url=snapshot.get('url','').replace('http://web.archive.org/','https://web.archive.org/',1)
        href=('<a rel="noopener noreferrer" href="'+esc(url)+'">'+esc(snapshot['timestamp'])+'</a>') if url and urlsplit(url).hostname=='web.archive.org' else '—'
        archive_rows+='<tr><td><a href="pages/'+esc(e['id'])+'.html">'+esc(e['id'])+'</a></td><td>'+esc(e['original'])+'</td><td>'+esc(e['status'])+'</td><td>'+href+'</td></tr>'
    put('archives.html',page('Архивные снимки: подтверждённые метаданные','<p>'+esc(evidence['note'])+'</p><p><a href="'+esc(evidence['run'])+'">Журнал проверки</a>'+followups+' · <a href="archive-evidence.json">JSON</a> · <a href="replays.html">Проверка содержимого</a></p><div class="scroll"><table><thead><tr><th>ID</th><th>Исходный URL</th><th>Результат</th><th>Снимок</th></tr></thead><tbody>'+archive_rows+'</tbody></table></div>'))
    shutil.copyfile(ROOT/'data'/'archive-evidence.json',OUT/'archive-evidence.json')
    audit=json.loads((ROOT/'data'/'portal-resource-audit.json').read_text(encoding='utf-8'))
    assets=audit['notice']['assets']
    counts=Counter(x['status'] for x in assets)
    asset_rows=''.join('<tr><td>'+esc(x['url'])+'</td><td>'+esc(x['kind'])+'</td><td>'+esc(x['status'])+'</td><td>'+esc(x.get('format','—'))+'</td><td>'+esc(x.get('timestamp','—'))+'</td></tr>' for x in assets)
    audit_body='<p>'+esc(audit['note'])+'</p><p>№6729: '+str(len(assets))+' ссылок, '+str(counts['signature-confirmed'])+' файлов подтверждено, '+str(counts['unresolved'])+' не получено; '+str(counts['external-not-fetched'])+' внешних/служебных и '+str(counts['dynamic-login-not-fetched'])+' динамический исключены.</p><div class="scroll"><table><thead><tr><th>Адрес</th><th>Тип ссылки</th><th>Статус</th><th>Формат</th><th>Дата снимка</th></tr></thead><tbody>'+asset_rows+'</tbody></table></div><p>№3577: HTML получен; прямых ссылок на каталог и подтверждённых адресов фан-сайтов нет. <a href="fansites.html">Отдельный официальный каталог</a>.</p><p><a href="portal-resource-audit.json">JSON проверки</a> · <a href="'+esc(audit['run'])+'">Журнал CI</a></p>'
    put('portal-audit.html',page('Проверка ресурсов официального портала',audit_body))
    shutil.copyfile(ROOT/'data'/'portal-resource-audit.json',OUT/'portal-resource-audit.json')

    shutil.copyfile(ROOT/'data'/'fan-child-navigation.json',OUT/'fan-child-navigation.json')
    replay_rows=''
    for e in replay['results']:
        snapshot=e.get('snapshot',{})
        url=e.get('url',snapshot.get('url','')).replace('http://web.archive.org/','https://web.archive.org/',1)
        href=('<a rel="noopener noreferrer" href="'+esc(url)+'">Wayback</a>') if url and urlsplit(url).hostname=='web.archive.org' else '—'
        replay_rows+='<tr><td>'+esc(e['id'])+'</td><td>'+esc(e['status'])+'</td><td>'+esc(e.get('title',''))+'</td><td>'+esc(e.get('bytes',''))+'</td><td>'+href+'</td></tr>'
    put('replays.html',page('Проверка содержимого архивных страниц','<p>'+esc(replay['note'])+'</p><p><a href="'+esc(replay['run'])+'">Журнал проверки</a> · <a href="replay-evidence.json">JSON со ссылками кандидатов</a></p><div class="scroll"><table><thead><tr><th>ID</th><th>Статус</th><th>Заголовок</th><th>Байт HTML</th><th>Архив</th></tr></thead><tbody>'+replay_rows+'</tbody></table></div>'))
    shutil.copyfile(ROOT/'data'/'replay-evidence.json',OUT/'replay-evidence.json')
    forum=json.loads((ROOT/'data'/'forum-index-evidence.json').read_text(encoding='utf-8'))
    dated=forum.get('datedReport',[])
    dated_rows=''.join('<tr><td>'+esc(x['id'])+'</td><td>'+esc(x.get('title',''))+'</td><td>'+esc(x['status'])+'</td><td>'+esc(x.get('post_count',''))+'</td></tr>' for x in dated)
    topic_rows=''.join('<li><a href="pages/'+id+'.html">'+esc(title)+'</a></li>' for id,title in [('200','Лук, следопыт и лучник'),('201','Вопросы новичков'),('202','Маги и оглушение'),('203','Характеристики и навыки')])
    dated_html='<h2>Ранние темы и проверка сообщений</h2><ul>'+topic_rows+'</ul><p><a href="'+esc(forum['datedRun'])+'">Датированный отчёт CI</a></p><div class="scroll"><table><thead><tr><th>ID</th><th>Заголовок</th><th>Статус</th><th>Блоки сообщений</th></tr></thead><tbody>'+dated_rows+'</tbody></table></div>'
    editorial=json.loads((ROOT/'data'/'forum-editorial.json').read_text(encoding='utf-8'))
    editorial_html='<h2>Русские конспекты конкретных сообщений</h2><p>'+esc(editorial['note'])+'</p><p><a href="'+esc(editorial['run'])+'">Отчёт редакционной выборки</a> · <a href="forum-editorial.json">JSON</a></p>'
    for thread in editorial['threads']:
        editorial_html+='<h3><a href="pages/'+esc(thread['id'])+'.html">'+esc(thread['title'])+'</a></h3><p><a href="'+esc(thread['snapshot'])+'">Архив темы</a></p><ol>'
        for post in thread['posts']:
            editorial_html+='<li><strong>№'+esc(post['post'])+' — '+esc(post['kind'])+'</strong><p>'+esc(post['summary'])+'</p></li>'
        editorial_html+='</ol>'
    editorial_html+='<p>Тема 201: 368 структурных блоков, кодировка требует восстановления. Тема 203: один блок, редактура не выполнена. Тема 202: снимок по проверенному запросу не найден.</p>'
    dated_html+=editorial_html
    shutil.copyfile(ROOT/'data'/'forum-editorial.json',OUT/'forum-editorial.json')
    forum_rows=''.join('<li><a href="pages/200.html">'+esc(t['title'])+'</a> · '+esc(t['thread'])+'</li>' for t in forum['selectedTopics'])
    put('forums.html',page('Восстановление форумов','<p>'+esc(forum['note'])+'</p><p><a href="'+esc(forum['run'])+'">Журнал</a> · <a href="forum-index-evidence.json">JSON</a></p><ul>'+forum_rows+'</ul><p><a href="pages/063.html">Ветка вопросов 2ch №16</a> · <a href="pages/199.html">Предыдущая ветка вопросов</a></p>'+dated_html))
    shutil.copyfile(ROOT/'data'/'forum-index-evidence.json',OUT/'forum-index-evidence.json')
    def options(values):
        return ''.join('<option value="'+esc(x)+'">'+esc(STATUS.get(x,x))+'</option>' for x in sorted(set(values)))
    controls='<div class="filters"><label>Поиск <input id="q" placeholder="Русский / 日本語"></label>'
    for field in ('category','status','priority'):
        labels={'category':'Категория','status':'Статус','priority':'Приоритет'}
        controls+='<label>'+labels[field]+' <select id="'+field+'"><option value="">Все</option>'+options(r[field] for r in rows)+'</select></label>'
    controls+='</div><p id="count" aria-live="polite"></p>'
    counts=Counter(r['status'] for r in rows)
    n_read=counts['read']
    progress='<p><label>Карточки с русским конспектом: '+str(n_read)+' из '+str(len(rows))+' ('+str(round(100*n_read/len(rows),1))+'%) <progress max="'+str(len(rows))+'" value="'+str(n_read)+'"></progress></label></p><p>Это прогресс по текущему реестру, не доля всего японского интернета и не процент полных переводов.</p>'
    stats=' · '.join(esc(STATUS.get(k,k))+': '+str(v) for k,v in sorted(counts.items()))
    put('catalog.html',page('Pandora Saga — японский архив знаний','<p><a href="library.html"><strong>Открыть библиотеку сайтов →</strong></a></p><p>Исследовательские карточки и справки. Полные русские страницы публикуются отдельно в библиотеке.</p><p><strong>'+str(len(rows))+' материалов · '+str(len(terms))+' терминов</strong></p>'+progress+'<p>'+stats+'</p><p><a href="archive.zip">Скачать офлайн-архив</a> · <a href="sources.json">Реестр JSON</a></p>'+controls+'<section id="cards">'+''.join(cards)+'</section><script src="search.js"></script>'))
    cross=json.loads((ROOT/'data'/'terminology-crosswalk.json').read_text(encoding='utf-8'))
    reader_count=build_reader(cross,put,page,esc,ROOT,OUT)
    assert len({x['id'] for x in cross['rows']})==len(cross['rows'])
    crossrows=''.join('<tr>'+''.join('<td>'+esc(v)+'</td>' for v in (x['jp'],x['en'],x['ru'],x['id'],', '.join(map(str,x['osIds'])),', '.join(x['osLabels']),x['osMatch']))+'</tr>' for x in cross['rows'])
    put('crosswalk.html',page('Сверка игровой терминологии по ID','<p>Источники: исходные японские названия Legacy 2.00, утверждённые русские переводы Modern и соответствия OS из Build Studio. Это соответствие названий, не доказательство равенства механик. Совпадение ID в таблице переводов отличается от сопоставления ID OS.</p><p><strong>'+str(len(cross['rows']))+' записей</strong> · <a href="terminology-crosswalk.json">JSON с версиями источников</a></p><label>Поиск <input id="termq" placeholder="JP / RU / EN / ID"></label><p id="termcount" aria-live="polite"></p><div class="scroll"><table><thead><tr><th>日本語</th><th>EN</th><th>RU</th><th>ID Modern/Old</th><th>ID OS</th><th>Подпись OS</th><th>Сопоставление</th></tr></thead><tbody id="termrows">'+crossrows+'</tbody></table></div><script src="terms.js"></script>'))
    shutil.copyfile(ROOT/'data'/'terminology-crosswalk.json',OUT/'terminology-crosswalk.json')
    fourth=json.loads((ROOT/'data'/'historical-fourth-jobs.json').read_text(encoding='utf-8'))
    assert set(fourth['sources'])<=set(ids)
    fourthrows=''.join('<tr>'+''.join('<td>'+esc(v)+'</td>' for v in (x['parent']['ru'],x['jp'],x['en'],x['ruProvisional'],x['parent']['osParentId'],'RU не подтверждён'))+'<td><a href="pages/'+esc(x['evidenceSourceId'])+'.html">Анонс</a></td></tr>' for x in fourth['rows'])
    put('fourth-jobs.html',page('Исторические профессии IV ступени (2013)','<p>'+esc(fourth['scope'])+'</p><p>Анонс: '+esc(fourth['announcementDate'])+' · релиз: '+esc(fourth['launchDate'])+' · <a href="pages/395.html">Пресс-релиз</a> · <a href="localized/428.html">Русская статья</a> · <a href="historical-fourth-jobs.json">JSON</a></p><label>Поиск <input id="termq" placeholder="JP / EN / RU / родитель"></label><p id="termcount" aria-live="polite"></p><div class="scroll"><table><thead><tr><th>III ступень</th><th>JP</th><th>EN</th><th>RU (предварительно)</th><th>ID родителя</th><th>Статус</th><th>Источник</th></tr></thead><tbody id="termrows">'+fourthrows+'</tbody></table></div><script src="terms.js"></script>'))
    shutil.copyfile(ROOT/'data'/'historical-fourth-jobs.json',OUT/'historical-fourth-jobs.json')
    shutil.copyfile(ROOT/'site'/'terms.js',OUT/'terms.js')
    termrows=''.join('<tr>'+''.join('<td>'+esc(t[k])+'</td>' for k in ('jp','english','ru','status','note'))+'</tr>' for t in terms)
    put('glossary.html',page('Словарь JP–EN–RU','<p>Подтверждённое название и контекстный перевод — разные статусы. Неизвестные названия сохраняются на японском до сверки. <a href="crosswalk.html">Полная таблица сверки названий по ID</a> · <a href="fourth-jobs.html">Исторические профессии IV ступени</a>.</p><div class="scroll"><table><thead><tr><th>日本語</th><th>EN</th><th>RU</th><th>Статус</th><th>Примечание</th></tr></thead><tbody>'+termrows+'</tbody></table></div>'))
    put('research.html',page('Методика и состояние исследования','<p>Приоритет A: механики, PvP, билды, исчезнувшие сообщества; B: исторический контекст; C: вспомогательные сведения.</p><h2>План восстановления</h2><p>Проверять японские Wiki и резервные редакции, вложения, каталог кланов, архивы 2ch/5ch и Shitaraba, Megalodon, постраничные каталоги блогов. Искать старые HTTP и HTTPS адреса в Wayback. Проверять авторство, дату, игровую версию и право на публикацию.</p><h2>Запросы</h2><p lang="ja">パンドラサーガ 攻略 / 検証 / 係数 / 熟練 / 戦争 指揮 / クラン / 質問スレ 過去ログ / ファンサイト イラスト / ステ振り / 技能振り</p><h2>Ограничения</h2><p>Снимки и изображения не скачаны; опубликованы авторские русские конспекты и ссылки. Полное сравнение с Modern/Old/OS ещё не выполнено. Старые домены могут быть подменены. Не открывайте исполняемые файлы и не вводите пароли.</p><p>Для формул фиксировать уровень, патч, экипировку, освоенность и условия эксперимента. Не переносить результаты японской версии на OS без независимой проверки.</p>'))
    exp=json.loads((ROOT/'data'/'historical-experiments.json').read_text(encoding='utf-8'))
    assert exp['sourceId'] in ids and exp['status']=='historical-player-hypothesis'
    ebody='<p><strong>Историческая гипотеза игрока, не подтверждённая формула OS.</strong></p><h2>'+esc(exp['skill']['ru'])+'</h2><p><code>'+esc(exp['formula'])+'</code></p><p>'+esc(exp['note'])+'</p><table><thead><tr><th>ИНТ</th><th>Бонус (%)</th></tr></thead><tbody>'+''.join('<tr><td>'+esc(x)+'</td><td>'+esc(y)+'</td></tr>' for x,y in exp['intExamples'])+'</tbody></table><p><a href="pages/'+esc(exp['sourceId'])+'.html">Карточка источника</a> · <a href="historical-experiments.json">JSON</a></p>'
    historical=json.loads((ROOT/'data'/'historical-observations.json').read_text(encoding='utf-8'))
    ebody+='<h2>Исторические контрольные измерения</h2><p>'+esc(historical['note'])+'</p>'
    for x in historical['observations']:
        assert x['sourceId'] in ids
        ebody+='<article><p>'+esc(x['date'])+' · '+esc(x['condition'])+'</p><p><code>'+esc(json.dumps(x['observed'],ensure_ascii=False))+'</code></p>'
        if 'simulator' in x: ebody+='<p>Тогдашний симулятор: <code>'+esc(json.dumps(x['simulator'],ensure_ascii=False))+'</code></p>'
        ebody+='<p>'+esc(x.get('note',''))+' <a href="pages/'+esc(x['sourceId'])+'.html">Источник</a></p></article>'
    ebody+='<p><a href="historical-observations.json">Скачать JSON измерений</a></p>'
    shutil.copyfile(ROOT/'data'/'historical-observations.json',OUT/'historical-observations.json')
    analysis=json.loads((ROOT/'data'/'measurement-analysis.json').read_text(encoding='utf-8'))
    ebody+='<h2>Анализ дополнительных исторических измерений</h2><p>'+esc(analysis['note'])+'</p>'
    for s in analysis['series']:
        assert s['sourceId'] in ids and s['status']=='historical-player-observation'
        ebody+='<article><h3>'+esc(s['title'])+'</h3><p>'+esc(s['date'])+' · '+esc(s['condition'])+'</p><div class="scroll"><table><thead><tr>'+''.join('<th scope="col">'+esc(c)+'</th>' for c in s['columns'])+'</tr></thead><tbody>'
        for row in s['rows']:
            assert len(row)==len(s['columns'])
            ebody+='<tr>'+''.join('<td>'+esc(c)+'</td>' for c in row)+'</tr>'
        ebody+='</tbody></table></div><p>'+esc(s['note'])+' <a href="pages/'+esc(s['sourceId'])+'.html">Источник</a></p></article>'
    ebody+='<p><a href="measurement-analysis.json">Скачать сводку анализа (JSON)</a></p>'
    shutil.copyfile(ROOT/'data'/'measurement-analysis.json',OUT/'measurement-analysis.json')
    put('experiments.html',page('Исторические эксперименты',ebody))
    shutil.copyfile(ROOT/'data'/'historical-experiments.json',OUT/'historical-experiments.json')
    # Preserve the old address of the merged duplicate without counting it as a new source.
    put('pages/172.html',page('Карточка объединена','<p>Источник перенесён в <a href="165.html">карточку 165</a>.</p>','../'))
    for name,obj in [('sources',rows),('glossary',terms)]:
        put(name+'.json',json.dumps(obj,ensure_ascii=False,indent=2))
    for f in (ROOT/'data').glob('*.csv'): shutil.copyfile(f,OUT/f.name)
    for f in ('style.css','search.js','nav.js','media.js','reader-links.js'): shutil.copyfile(ROOT/'site'/f,OUT/f)
    assert len(list((OUT/'pages').glob('*.html')))==len(rows)+1
    import os
    from publication_manifest import build_manifest,digest
    commit=os.environ.get('GITHUB_SHA','local-build')
    publication=build_manifest(lambda p:(OUT/p).read_bytes(),commit)
    (OUT/'publication-manifest.json').write_bytes(publication)
    put('release.json',json.dumps({'commit':commit,'localizedPages':len(ready),'publicationManifestSha256':digest(publication)},ensure_ascii=False))
    with zipfile.ZipFile(OUT/'archive.zip','w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(OUT.rglob('*')):
            if p.is_file() and p.name!='archive.zip': z.write(p,p.relative_to(OUT))
    with zipfile.ZipFile(OUT/'archive.zip') as z: assert z.testzip() is None
    print(json.dumps({'sites':site_count,'official':official_count,'media_links':media_count,'registered_fansites':fan_count,'sources':len(rows),'terms':len(terms),'crosswalk':len(cross['rows']),'reader_terms':reader_count,'statuses':counts},ensure_ascii=False))
if __name__=='__main__': main()
