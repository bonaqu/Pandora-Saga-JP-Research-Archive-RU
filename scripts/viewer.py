"""Compatibility routes: show a local edition or explicit pending state."""
from urllib.parse import urlsplit
def write(row,archive,put,page,esc,ready):
    rid=row['id'];e=archive.get(rid,{});s=e.get('snapshot',{})
    retrieved=bool(e.get('htmlRetrieved') and s.get('available') and urlsplit(s.get('url','')).hostname=='web.archive.org')
    done=rid in ready
    body=('<p><a class="read-primary" href="../localized/'+esc(rid)+'.html">Открыть локальную русскую страницу</a></p>' if done else '<p class="notice">Полная русская страница ещё не опубликована. Внешние переводчики не используются.</p>')
    body+='<p><a href="../queue.html">Очередь восстановления</a> · <a href="../pages/'+esc(rid)+'.html">Учёт источника</a></p>'
    put('translated/'+rid+'.html',page(row['ru']+' — состояние локализации',body,'../'))
    return {'id':rid,'url':row['url'],'mode':'local-reviewed' if done else 'pending','localPath':'localized/'+rid+'.html' if done else None,'archiveHtmlRetrieved':retrieved}
