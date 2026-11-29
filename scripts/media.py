from urllib.parse import urlsplit
import json
def build_media(put,page,esc,root,out,rows):
    data=json.loads((root/'data/official-media.json').read_text(encoding='utf-8'))
    reg={r['id']:r for r in rows}
    sections={'concept':'Концепт-арты','screens':'Скриншоты','skills':'Иконки навыков','kit':'Фан-кит','other':'Оформление и другие ресурсы'}
    buckets={k:[] for k in sections}
    for x in data['assets']:
        u=x['url'];p=urlsplit(u).path
        if urlsplit(u).hostname not in ('pandorasaga.com','www.pandorasaga.com'):continue
        k='concept' if '/concept/' in p else 'screens' if '/screen_shot_img/' in p else 'skills' if '/skill_img/' in p else 'kit' if p.endswith('.zip') else 'other'
        a='<a rel="noopener noreferrer" target="_blank" href="https://web.archive.org/web/*/'+esc(u)+'">'+esc(p.rsplit('/',1)[-1])+'</a>'
        sources=' · '.join('<a href="pages/'+esc(i)+'.html">'+esc(reg[i]['ru'])+'</a>' for i in x['sourceIds'])
        buckets[k].append('<tr><td>'+a+'</td><td>'+esc(x['type'])+'</td><td>'+sources+'</td><td>Адрес найден; файл не подтверждён</td></tr>')
    body='<p class="notice">'+esc(data['note'])+'</p><p><strong>'+str(len(data['assets']))+' уникальных адресов</strong> · <a href="rights.html">Условия использования</a> · <a href="'+esc(data['run'])+'">Журнал обнаружения</a> · <a href="official-media.json">JSON</a></p>'
    for k,title in sections.items():
        if buckets[k]:body+='<details '+('open' if k!='other' else '')+'><summary>'+esc(title)+' ('+str(len(buckets[k]))+')</summary><div class="scroll"><table><thead><tr><th>Файл / поиск архива</th><th>Тип</th><th>Источник</th><th>Статус</th></tr></thead><tbody>'+''.join(buckets[k])+'</tbody></table></div></details>'
    put('media.html',page('Оригинальные японские медиа — реестр',body))
    (out/'official-media.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    return len(data['assets'])
