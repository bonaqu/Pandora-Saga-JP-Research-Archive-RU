"""Original visual and navigational reconstruction. No unpublished source text is presented as translated."""
from pathlib import Path
import json,shutil
SECTIONS=[
 ('index','Главная',None,[]),
 ('overview','Об игре','overview',['213','283']),
 ('races','Расы','races',['296','298','300','302','304','306']),
 ('classes','Классы','jobs',['308','310','312','313']),
 ('wars','PvP и войны','pvp',['307','309','311','314']),
 ('beginner','Руководство новичка',None,['214','215','282','285','287','290','293','294']),
 ('news','Новости и объявления',None,['444','188','380'])
]
def build_portal_preview(root,out,rows,ready,put,page,esc):
    byid={r['id']:r for r in rows}
    evidence=json.loads((root/'data/archive-evidence.json').read_text(encoding='utf-8'))
    snapshots={x['id']:x for x in evidence['results']}
    base='portal-preview/'
    for name in ('style.css','crest.svg','sword-placeholder.svg'):
        target=out/base/name;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(root/'portal-preview'/name,target)
    facts=json.loads((root/'portal-preview'/'section-tables.json').read_text(encoding='utf-8'))
    honor=json.loads((root/'portal-preview'/'honor-tables.json').read_text(encoding='utf-8'))
    records=[]
    for key,title,wiki_anchor,ids in SECTIONS:
        menu=''.join('<a '+('aria-current="page" ' if key==k else '')+'href="'+k+'.html">'+esc(t)+'</a>' for k,t,_,_ in SECTIONS)
        sections=''.join('<a class="portal-section" href="'+k+'.html"><span class="portal-icon" aria-hidden="true">'+str(i).zfill(2)+'</span><strong>'+esc(t)+'</strong><small>Открыть раздел</small></a>' for i,(k,t,_,_) in enumerate(SECTIONS[1:],1))
        if key=='index':
            content='<div class="portal-intro"><h2>Исторический японский портал</h2><p>Русская реконструкция навигации. Выберите раздел.</p></div><div class="portal-tiles">'+sections+'</div>'
        else:
            cards=[]
            for rid in ids:
                r=byid[rid];snap=snapshots.get(rid,{});stamp=snap.get('snapshot',{}).get('timestamp','')
                state='Русская страница готова' if rid in ready else ('Архивный HTML ранее получен' if snap.get('htmlRetrieved') else 'Полная локализация не опубликована')
                cards.append('<div class="portal-entry"><h3>'+esc(r['ru'])+'</h3><span class="portal-status">'+esc(state)+'</span>'+('<a href="../localized/'+rid+'.html">Читать</a>' if rid in ready else '<span class="portal-pending">Текст оригинала не опубликован здесь</span>')+'</div>')
                records.append({'sourceId':rid,'section':key,'snapshot':stamp or None,'localPath':'localized/'+rid+'.html' if rid in ready else None})
            content='<h2>'+esc(title)+'</h2><div class="portal-entries">'+''.join(cards)+'</div>'
            if key=='news':content+='<p><a href="news/6729.html">Парное оружие — страница по предоставленным данным</a></p>'
            if wiki_anchor and '428' in ready:content+='<div class="portal-related"><h3>Доступный русский материал</h3><p>Полный соответствующий раздел японской Википедии, не перевод официального портала.</p><a href="../localized/428.html#'+wiki_anchor+'">Открыть раздел русской статьи</a></div>'
        if key=='wars':content+='<p><a href="honor.html">Честь и титулы — исторические таблицы</a></p>'
        for block in facts.get(key,[]):
            header=''.join('<th scope="col">'+esc(x)+'</th>' for x in block['headers'])
            table=''.join('<tr>'+''.join('<td>'+esc(x)+'</td>' for x in row)+'</tr>' for row in block['rows'])
            source=(block.get('source','')+' · '+block.get('stamp','')).strip(' ·') if 'source' in block else 'Источники: '+', '.join(byid[i]['url'] for i in block['sources'])
            content+='<div class="portal-facts"><h3>'+esc(block['title'])+'</h3><div class="portal-table-scroll"><table><thead><tr>'+header+'</tr></thead><tbody>'+table+'</tbody></table></div><p class="portal-status">'+esc(source)+'</p><p class="portal-status">Исторические фактические данные; не утверждение об актуальном сервере и не полный перевод первоисточника.</p></div>'
        credits=''.join('<li>'+esc(byid[rid]['ru'])+': <span>'+esc(byid[rid]['url'])+'</span></li>' for rid in ids)
        body='<div class="portal-preview"><div class="portal-mast"><img src="crest.svg" width="72" height="72" alt="Авторская эмблема реконструкции"><div><div class="portal-brand">PANDORA SAGA</div><small>日本版 · исторический портал</small></div></div><nav class="portal-menu" aria-label="Разделы реконструкции">'+menu+'</nav><div class="portal-note">МАКЕТ · самостоятельная реконструкция дизайна. Не оригинальный HTML и не полный перевод.</div><div class="portal-frame"><aside><h3>Разделы</h3>'+menu+'</aside><section>'+content+'</section></div><footer class="portal-credits"><p>Исторический источник: pandorasaga.com. Gonzo Rosso / Rosso Index / Willoo Entertainment — исторические операторы. Графика и оформление макета созданы заново.</p>'+(('<details><summary>Адреса первоисточников</summary><ul>'+credits+'</ul></details>') if credits else '')+'</footer></div>'
        put(base+key+'.html',page('Официальный портал — '+title,body,'../','style.css'))
    body='<div class="portal-preview"><div class="portal-note">Исторический справочник: японский снимок 2010 года. Не полный перевод страницы и не параметры действующего сервера.</div><p><a href="wars.html">Назад к PvP и войнам</a></p><p>'+esc(honor['notes'])+'</p>'
    for i,block in enumerate(honor['blocks']):
        header=''.join('<th scope="col">'+esc(x)+'</th>' for x in block['headers'])
        table=''.join('<tr>'+''.join('<td>'+esc(x)+'</td>' for x in row)+'</tr>' for row in block['rows'])
        body+='<section class="portal-facts" id="honor-'+str(i)+'"><h2>'+esc(block['title'])+'</h2><div class="portal-table-scroll"><table><thead><tr>'+header+'</tr></thead><tbody>'+table+'</tbody></table></div></section>'
    body+='<p class="portal-credits">'+esc(honor['source'])+' · '+esc(honor['stamp'])+' · SHA-256: '+esc(honor['sourceSha256'])+'</p><p><a href="honor-tables.json">Данные JSON</a></p></div>'
    put(base+'honor.html',page('Честь и дворянские титулы',body,'../','style.css'))
    put(base+'honor-tables.json',json.dumps(honor,ensure_ascii=False,indent=2))
    body=(root/'portal-preview/news/6729-body.html').read_text(encoding='utf-8')
    put(base+'news/6729.html',page('Парное оружие — 25.04.2013', '<div class="portal-preview">'+body+'</div>','../../','../style.css'))
    put(base+'index.json',json.dumps({'status':'navigation-preview-not-localized','sections':[x[0] for x in SECTIONS],'records':records},ensure_ascii=False,indent=2))
