from urllib.parse import urlsplit
import json
def build_media(put,page,esc,root,out,rows):
    data=json.loads((root/'data/official-media.json').read_text(encoding='utf-8'))
    reg={r['id']:r for r in rows}
    sections={'concept':'Концепт-арты','screens':'Скриншоты','skills':'Иконки навыков','kit':'Фан-кит','other':'Оформление и другие ресурсы'}
    buckets={k:[] for k in sections}; previews=[]
    for x in data['assets']:
        u=x['url'];p=urlsplit(u).path
        if urlsplit(u).hostname not in ('pandorasaga.com','www.pandorasaga.com'):continue
        k='concept' if '/concept/' in p else 'screens' if '/screen_shot_img/' in p else 'skills' if '/skill_img/' in p else 'kit' if p.endswith('.zip') else 'other'
        probe=x.get('probe',{})
        snap=probe.get('snapshot',{})
        capture=snap.get('url','').replace('http://web.archive.org/','https://web.archive.org/',1)
        if urlsplit(capture).hostname!='web.archive.org':capture=''
        a='<a rel="noopener noreferrer" target="_blank" href="https://web.archive.org/web/*/'+esc(u)+'">'+esc(p.rsplit('/',1)[-1])+'</a>'
        if capture:
            a+=' · <a target="_blank" rel="noopener noreferrer" href="'+esc(capture)+'">Снимок</a>'
        status={'signature-confirmed':'Сигнатура подтверждена; целостность не проверена','request-failed':'Ошибка запроса','unconfirmed-response':'Формат не подтверждён','no-snapshot-reported':'Снимок не найден','outside-period':'Снимок вне периода'}.get(probe.get('status'),'Адрес найден; файл не подтверждён')
        if capture and probe.get('status')=='signature-confirmed' and probe.get('kind') in ('jpeg','png','gif'):
            import re
            raw=re.sub(r'/web/(\d{4,14})[a-z_]*/',r'/web/\1id_/',capture,count=1)
            label=p.rsplit('/',1)[-1]
            previews.append('<article class="media-preview"><h3>'+esc(label)+'</h3><p class="meta">'+esc(sections[k])+' · '+esc(snap['timestamp'][:4]+'-'+snap['timestamp'][4:6]+'-'+snap['timestamp'][6:8])+'</p><button type="button" class="load-media" data-src="'+esc(raw)+'" data-label="'+esc(label)+'">Показать оригинал</button><div class="media-slot" aria-live="polite"></div><p><a target="_blank" rel="noopener noreferrer" href="'+esc(capture)+'">Открыть архивный файл</a></p></article>')
        integrity=x.get('integrity',{})
        if integrity.get('status')=='integrity-confirmed':
            status='Файл целиком проверен · '+str(integrity['width'])+'×'+str(integrity['height'])+' · '+str(integrity['bytes'])+' байт'
        sources=' · '.join('<a href="pages/'+esc(i)+'.html">'+esc(reg[i]['ru'])+'</a>' for i in x['sourceIds'])
        buckets[k].append('<tr><td>'+a+'</td><td>'+esc(x['type'])+'</td><td>'+sources+'</td><td>'+esc(status)+'</td></tr>')
    tested=sum(bool(x.get('probe')) for x in data['assets']);confirmed=sum(x.get('probe',{}).get('status')=='signature-confirmed' for x in data['assets'])
    intact=sum(x.get('integrity',{}).get('status')=='integrity-confirmed' for x in data['assets'])
    body='<p>Целостность файлов: '+str(intact)+' / '+str(len(data['assets']))+'<br><progress max="'+str(len(data['assets']))+'" value="'+str(intact)+'"></progress></p><p><a href="'+esc(data['imageIntegrityRun'])+'">Протокол полной проверки</a></p><p>Проверено '+str(tested)+' из '+str(len(data['assets']))+' адресов; сигнатура подтверждена: '+str(confirmed)+'<br><progress max="'+str(len(data['assets']))+'" value="'+str(confirmed)+'"></progress></p><p><a href="'+esc(data['probeRuns'][-1])+'">Журнал проверки файлов</a></p><p class="notice">'+esc(data['note'])+'</p><p><strong>'+str(len(data['assets']))+' уникальных адресов</strong> · <a href="rights.html">Условия использования</a> · <a href="'+esc(data['run'])+'">Журнал обнаружения</a> · <a href="official-media.json">JSON</a></p>'
    body+='<h2>Просмотр найденных изображений</h2><p>Оригинал загружается из Wayback только по нажатию. При недоступности можно открыть историческую ссылку отдельно.</p><div class="media-grid">'+''.join(previews)+'</div><script src="media.js"></script>'
    kit=data.get('kitIntegrity')
    if kit:
        body+='<article><h2>Оригинальный фан-кит: целостность ZIP подтверждена</h2><p>'+str(kit['bytes'])+' байт · '+str(kit['entries'])+' записей · проверка CRC успешна.</p><p>33 JPEG, 4 GIF, 1 PNG, 5 служебных DB; остальные записи — каталоги. Отдельный файл лицензии не обнаружен по именам.</p><p>SHA-256: <code>'+esc(kit['sha256'])+'</code></p><p><a href="'+esc(kit['run'])+'">Журнал проверки</a> · <a href="rights.html">Условия использования</a>. ZIP не размещён локально.</p></article>'
    for k,title in sections.items():
        if buckets[k]:body+='<details '+('open' if k!='other' else '')+'><summary>'+esc(title)+' ('+str(len(buckets[k]))+')</summary><div class="scroll"><table><thead><tr><th>Файл / поиск архива</th><th>Тип</th><th>Источник</th><th>Статус</th></tr></thead><tbody>'+''.join(buckets[k])+'</tbody></table></div></details>'
    put('media.html',page('Оригинальные японские медиа — реестр',body))
    (out/'official-media.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    return len(data['assets'])
