"""Build the separate encrypted official portal without changing the audited R51 viewer.

Only the portal envelope, its public shell and aggregate navigation enter Pages.
The private ZIP preserves original archive identifiers and has three companion views.
"""
import hashlib
import json
import re
from pathlib import Path
from publish_reader_release import publish, validate_release

ENTRY = 'e6a4cbbdffa35cd4be622dbb'
MAY = '7b2996d952192d18a0834b48'
EARLY = '3de325019245adeb54fcd90d'
INTRO = 'b4299d93dddc178716af4bb5'
DEMOS = 'd52d1c5979bfa144e54828a1'
GUIDE = '74a58227cde91d18854fefe3'
CATALOG = 'ab6473e792da695ab1283c26'
PAGES = 374
EXTRAS = 3
ZIP_SHA = '61e76e529d2a4fdf93d7dfe1d4c05a0837dafaa9ed878d978434542a94ea7071'
ROOT = Path(__file__).resolve().parents[1]

def once(text, expected, updated):
    if text.count(expected) != 1:
        raise ValueError('Portal template contract changed: '+expected[:60])
    return text.replace(expected,updated,1)

def version(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]

def verify_counts(m):
    if (m['zipSha256'] != ZIP_SHA or m['pages'] != PAGES+EXTRAS or m['translated'] != m['pages']
            or m['filename'] != 'Pandora-Saga-RU-Private-Review-R54.zip'):
        raise ValueError('Portal release/catalog mismatch')

def landing(classic):
    # The directory below remains bound to its unchanged 431-page multi-site archive.
    hero = f'''<section id="portal-r54" class="library-hero" aria-labelledby="portal-name">
<div><p class="library-kicker">ОФИЦИАЛЬНЫЙ ПОРТАЛ · РУССКАЯ ВЕРСИЯ · R54</p>
<h2 id="portal-name">Pandora Saga</h2>
<p>Версия от 20 февраля 2020 года. {PAGES} архивные страницы, анимированные шапки и меню без Flash. Для входа нужен прежний личный ключ.</p>
<a class="read-primary" href="portal.html#site={ENTRY}">Открыть портал 2020 →</a>
<p><a href="portal.html#page={CATALOG}">Все страницы портала</a> · <a href="portal.html#page={GUIDE}">Курс новобранца</a></p></div>
<div><p class="library-kicker">ИСТОРИЧЕСКИЕ ВЕРСИИ</p>
<p><a href="portal.html#page={MAY}"><strong>Май 2013</strong> · Весенняя главная и баннеры</a></p>
<p><a href="portal.html#page={EARLY}"><strong>Ноябрь 2010</strong> · Первая шапка и меню</a></p>
<p><a href="portal.html#page={INTRO}">Вступление</a> · <a href="portal.html#page={DEMOS}">Две мини-игры</a></p>
<p class="meta">Промежуточная реконструкция. Часть иллюстраций и эффектов пока утрачена. Серверные функции отключены.</p></div></section>'''
    old='<section class="library-hero">'
    classic=once(classic,old,hero+old)
    classic=once(classic,'<h2>История Pandora Saga</h2>','<h2>Все сайты · R51</h2>')
    old_entry=f'<a class="site-menu-entry" href="private-review.html#site={ENTRY}">'
    fresh=f'<a class="site-menu-entry" href="portal.html#site={ENTRY}"><span>Портал на русском · R54</span><small>pandorasaga.com/ · {PAGES} стр. · личный архив (по ключу)</small></a>'
    classic=once(classic,old_entry,fresh+old_entry)
    classic=once(classic,old_entry+'<span>Официальный сайт Pandora Saga</span>',old_entry+'<span>Официальный сайт Pandora Saga · R51</span>')
    return once(classic,'>Открыть архив</a>','>Открыть прежний архив</a>')

def scripts(cloud,reader):
    # Keep the same non-exportable CryptoKey. Scope the encrypted cache and the
    # opt-in manual ZIP store to this viewer. No site or page scripts are enabled.
    cloud=once(cloud,"new URL('reader-release/',location.href)","new URL('official-release/',location.href)")
    cloud=once(cloud,"['reader','cipher']","['reader','cipher','official-cipher']")
    cloud=once(cloud,"if(action==='delete'&&slot==='reader')s.delete('cipher');",
               "if(action==='delete'&&slot==='reader'){s.delete('cipher');s.delete('official-cipher');}")
    if cloud.count("storage(action,'cipher',")!=2:
        raise ValueError('Changed cache adapter')
    cloud=cloud.replace("storage(action,'cipher',","storage(action,'official-cipher',")
    cloud=once(cloud,'let sum=0;',f"""if(m.zipSha256!=='{ZIP_SHA}'||m.pages!=={PAGES+EXTRAS}||m.translated!==m.pages)fail('Сборка портала изменилась. Обновите страницу.');
  let sum=0;""")
    # Bound simultaneous inflate streams and retain the original inventory
    # order, size ceilings, CRC and per-page digest checks.
    reader=once(reader,'const entries=new Map();for(const [name,r] of records){',
                """const entries=new Map(),jobs=Array.from(records);
  for(let offset=0;offset<jobs.length;offset+=8){
    const chunk=jobs.slice(offset,offset+8);
    const decoded=await Promise.all(chunk.map(async ([name,r])=>{""")
    reader=once(reader,'entries.set(name,data);}',
                """return data;}));
    chunk.forEach(([name],i)=>entries.set(name,decoded[i]));
  }""")
    reader=once(reader,'async function readZip(input){','async function readZip(input,progress){')
    reader=once(reader,'async function openReview(input){','async function openReview(input,progress){')
    reader=once(reader,'const entries=await readZip(input),raw=', 'const entries=await readZip(input,progress),raw=')
    reader=once(reader,'chunk.forEach(([name],i)=>entries.set(name,decoded[i]));',
                """chunk.forEach(([name],i)=>entries.set(name,decoded[i]));
    if(progress&&(entries.size%96===0||entries.size===jobs.length))progress(entries.size,jobs.length);""")
    reader=once(reader,'const opened=await openReview(bytes);',
                """const opened=await openReview(bytes,(count,total)=>{
      if(token!==generation)return;
      const label='Проверяю файлы портала · '+count+' / '+total;
      updateStatus.textContent=label;
      if(fromCloud)cloudStatus.textContent=label;
    });""")
    reader=once(reader,'current=path;siteVisits.set(',
                """current=path;
  const years=el('portal-years');
  years.hidden=reviewHash!==versionStatus.dataset.baseline;
  for(const a of years.querySelectorAll('a')){
    if(a.hash===pageBookmark(path))a.setAttribute('aria-current','page');
    else a.removeAttribute('aria-current');
  }
  siteVisits.set(""")
    reader=once(reader,"'pandora-private-review-v1'","'pandora-official-review-v1'")
    reader=once(reader,"'pandora-reader-preferences-v1'","'pandora-official-preferences-v1'")
    reader=once(reader,"'private-review.js?'","'portal-reader.js?'")
    reader=once(reader,"'id class lang dir style title alt width","'data-related data-older data-fitting id class lang dir style title alt width")
    reader=once(reader,"if(['input','textarea','select','button'].includes(tag))node.setAttribute('disabled','');",
                """// Strictly the local, CSS-driven controls of the pinned, verified edition.
    const passive=reviewHash===versionStatus.dataset.baseline&&creditPage?.scope==='pandorasaga.com/'&&
      (node.matches('input.ps-radio[type="radio"],button.ps-key[type="button"]'));
    if(!passive&&['input','textarea','select','button'].includes(tag))node.setAttribute('disabled','');""")
    reader=once(reader,"if(!official&&p.title.trim())return pageLabel(p);",
                "if(official&&['archive','companion'].includes(p.kind)&&p.title.trim())return p.title.trim().slice(0,200);\n  if(!official&&p.title.trim())return pageLabel(p);")
    reader=once(reader,"controls.hidden=false;setReaderOpen(true);",
                """controls.hidden=false;setReaderOpen(true);
    if(!hadReview&&hash===versionStatus.dataset.baseline){
      if(!location.hash)window.history.replaceState(null,'','#site="""+ENTRY+"""');
      settingsSummary.textContent='Настройки портала · R54';
      zoom.value='fit';
      settings.open=false;
      setFocus(true);
    }""")
    return cloud,reader

def reader_html(template,cloud,reader):
    for old,new,data in [('reader-cloud','portal-cloud',cloud),('private-review','portal-reader',reader)]:
        template,n=re.subn(re.escape(old)+r'\.js\?v=[0-9a-f]{16}',new+'.js?v='+version(data),template)
        if n!=1:
            raise ValueError('Missing versioned script')
    template,n=re.subn(r'data-baseline="[a-f0-9]{64}" data-extended="[a-f0-9]*"',f'data-baseline="{ZIP_SHA}" data-extended=""',template)
    if n!=1:
        raise ValueError('Missing reader version')
    template,n=re.subn(r'Сборка на сервере: \d+ русских страниц из \d+\.',f'R54 · {PAGES} архивные страницы и три дополнительных экрана. Загрузка около 150 МБ.',template)
    if n!=1:
        raise ValueError('Missing reader status')
    template=template.replace('Архив японских сайтов Pandora Saga','Pandora Saga · Официальный портал на русском · R54')
    template=once(template,'<h2>Открыть архив</h2>','<h2>Открыть портал R54</h2>')
    # In page-only mode keep one compact toolbar. Esc or the focus button
    # restores the full archive controls without reloading any content.
    style="""<style>
#portal-years:not([hidden]){display:flex;align-items:center;gap:3px}
#portal-years a{font:600 14px/1.3 system-ui,sans-serif;font-variant-numeric:tabular-nums;color:#e8d2a5;text-decoration:none;padding:7px 10px;border:1px solid #554b3c;border-radius:6px;background:#282722}
#portal-years a:is(:hover,:focus-visible){color:#fff7d3;background:#503b21;border-color:#deb56a}
#portal-years a[aria-current]{background:#e5c28a;color:#271c0c;border-color:#f6dfa9}
body.reader-open.archive-focus>header,body.reader-open.archive-focus .reader-site-strip,body.reader-open.archive-focus #reader-site-origin{display:none}
body.reader-open.archive-focus:has(.reader-settings:not([open]))>main{padding:0;gap:0;max-width:none;width:100%}
body.reader-open.archive-focus .reader-view,body.reader-open.archive-focus .reader-toolbar{border-radius:0}
body.reader-open.archive-focus #private-review-bookmark-status{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
body.reader-open.archive-focus .reader-toolbar{padding:5px 9px}
@media(max-width:1050px){
 #portal-years{order:3;flex:1 0 100%;justify-content:center}
 #portal-years a{padding:4px 13px;font-size:13px}
}
</style>"""
    template=once(template,'<body>',style+'<body>')
    years=f'<div id="portal-years" role="group" aria-label="Главные страницы по годам" hidden><a href="#page={EARLY}">2010</a><a href="#page={MAY}">2013</a><a href="#page={ENTRY}">2020</a></div>'
    actions='<div class="reader-actions">'
    template=once(template,actions,years+actions)
    return once(template,'<a href="archive-catalog.html">Полный указатель страниц</a>','<a href="index.html">Выбор года и другие сайты</a>')

def render(out):
    def read(name):
        return (out/name).read_text(encoding='utf-8')
    cloud,reader=scripts(read('reader-cloud.js'),read('private-review.js'))
    home=landing(read('classic.html'))
    return {'portal-cloud.js':cloud,'portal-reader.js':reader,
            'portal.html':reader_html(read('private-review.html'),cloud,reader),
            'index.html':home,'library.html':home}

def build(out):
    verify_counts(publish(ROOT/'data'/'official-release',out/'official-release'))
    if (out/'index.html').read_bytes()!=(out/'library.html').read_bytes():
        raise ValueError('Unexpected library entry')
    (out/'classic.html').write_bytes((out/'index.html').read_bytes())
    for name,value in render(out).items():
        (out/name).write_text(value,encoding='utf-8')

def check(out):
    m=validate_release(out/'official-release')
    verify_counts(m)
    if m!=validate_release(ROOT/'data'/'official-release'):
        raise ValueError('Unexpected encrypted release')
    for name,value in render(out).items():
        assert (out/name).read_bytes()==value.encode('utf-8'),name
    shell=(out/'portal.html').read_text(encoding='utf-8')
    assert 'sandbox="allow-same-origin"' in shell and 'allow-scripts' not in shell
    for entry in (EARLY,MAY,ENTRY):
        assert shell.count('href="#page='+entry+'"')==1
    print('Official portal shell, classic entry and encrypted release checked:',m['pages'],m['zipSha256'])

def verify_live(fetch,query):
    m=validate_release(ROOT/'data'/'official-release')
    verify_counts(m)
    assert fetch('official-release/manifest.json'+query)==(ROOT/'data'/'official-release'/'manifest.json').read_bytes()
    assert b'id="portal-r54"' in fetch('index.html'+query)
    shell=fetch('portal.html'+query).decode('utf-8')
    cloud,reader=scripts(*[(ROOT/'site'/p).read_text(encoding='utf-8') for p in ('reader-cloud.js','private-review.js')])
    for name,data in [('portal-cloud.js',cloud),('portal-reader.js',reader)]:
        path=name+'?v='+version(data)
        assert path in shell and fetch(path)==data.encode('utf-8')
    digest=hashlib.sha256()
    for part in m['parts']:
        data=fetch('official-release/'+part['file']+query,compressed=True)
        assert len(data)==part['bytes'] and hashlib.sha256(data).hexdigest()==part['sha256']
        digest.update(data)
    assert digest.hexdigest()==m['ciphertextSha256']
    print('Live R54 release verified:',m['pages'],len(m['parts']),'parts',m['zipSha256'])
