"""Public navigation metadata for a locally opened review ZIP, never a mirror."""
import json,re
from collections import Counter

FIELDS={'id','title','scope','capture','status','limited','placeholders'}
STATES={'translated','no-compatible-edition','conflicting-compatible-editions'}

def validate_catalog(data,assembly):
    if set(data)!={'version','status','reviewSha256','pages'} or data['version']!=1 or data['status']!='local-archive-catalog-only':
        raise ValueError('Invalid local archive catalog')
    if not re.fullmatch('[a-f0-9]{64}',data['reviewSha256']):
        raise ValueError('Invalid review SHA-256')
    rows=data['pages']
    if not isinstance(rows,list) or not rows:
        raise ValueError('Empty catalog')
    ids=set()
    for r in rows:
        if set(r)!=FIELDS or not re.fullmatch('[a-f0-9]{24}',r['id']) or r['id'] in ids:
            raise ValueError('Unexpected fields or ambiguous page ID')
        ids.add(r['id'])
        if any(not isinstance(r[k],str) or not r[k].strip() or len(r[k])>240 or any(ord(c)<32 for c in r[k]) for k in ('title','scope')):
            raise ValueError('Invalid catalog title or scope')
        if not re.fullmatch('[0-9]{14}',r['capture']) or r['status'] not in STATES or type(r['limited']) is not bool or type(r['placeholders']) is not int or r['placeholders']<0:
            raise ValueError('Invalid capture metadata')
    stats=Counter(r['status'] for r in rows)
    review=assembly['privateReview']
    baseline=review['navigation']['archiveSha256']
    pilot=assembly.get('localStaticPilot',{})
    current_extended=pilot.get('baseReviewSha256')==baseline and data['reviewSha256']==pilot.get('reviewSha256')
    current_baseline=data['reviewSha256']==baseline
    current=current_extended or current_baseline
    if current:
        if len(rows)!=assembly['formats']['html'] or stats['translated']!=review['appliedHtml']:
            raise ValueError('Catalog count does not match review')
        expected=pilot['placeholderAfter'] if current_extended else review['visual']['placeholderImages']
        if sum(r['placeholders'] for r in rows)!=expected:
            raise ValueError('Catalog image placeholder count mismatch')
        w=review['workload']
        if sum(r['limited'] for r in rows)!=w.get('limitedTranslatedHtml',0)+w.get('limitedUntranslatedHtml',0):
            raise ValueError('Catalog limited capture count mismatch')
    return current,stats

def build_catalog(data,assembly,put,page,esc):
    current,stats=validate_catalog(data,assembly)
    rows=sorted(data['pages'],key=lambda r:(r['scope'].lower(),r['capture'],r['id']))
    scopes=sorted({r['scope'] for r in rows})
    options=''.join('<option value="'+esc(s)+'">'+esc(s)+'</option>' for s in scopes)
    body='<p><a href="index.html">← Библиотека</a> · <a href="private-review.html">Открыть архивный ZIP</a></p>'
    body+='<p>Это указатель страниц локального архива, а не публикация их полного содержимого. Открытие страницы требует соответствующего ZIP на вашем устройстве.</p>'
    body+='<p id="archive-catalog-version" class="meta">'+('Актуальный указатель расширенной или базовой сборки.' if current else 'Указатель предыдущей сборки: состав нового ZIP может отличаться.')+'</p>'
    body+='<p><strong>'+str(len(rows))+' HTML · '+str(stats['translated'])+' русских редакций · '+str(len(scopes))+' областей</strong></p>'
    body+='<div class="private-review-controls"><label>Название или сайт <input id="archive-catalog-search" type="search"></label><label>Сайт <select id="archive-catalog-scope"><option value="">Все сайты</option>'+options+'</select></label><label>Язык <select id="archive-catalog-language"><option value="">Все</option><option value="ru">Русские редакции</option><option value="jp">Японские исходники</option></select></label></div><p id="archive-catalog-count" role="status" aria-live="polite"></p><section id="archive-catalog-list">'
    for r in rows:
        lang='ru' if r['status']=='translated' else 'jp'
        date=r['capture']; date=date[:4]+'-'+date[4:6]+'-'+date[6:8]
        body+='<article class="archive-catalog-entry" data-scope="'+esc(r['scope'])+'" data-language="'+lang+'"><h3>'+esc(r['title'])+'</h3><p class="meta">'+esc(r['scope'])+' · '+date+' · '+('Русская редакция' if lang=='ru' else 'Японский исходник')+(' · Ограниченный снимок' if r['limited'] else '')+' · Заглушек: '+str(r['placeholders'])+'</p><p><a class="read-primary" href="private-review.html#page='+r['id']+'">Открыть из своего ZIP</a></p></article>'
    body+='</section><script src="archive-catalog.js"></script>'
    put('archive-catalog.html',page('Указатель подготовленных архивных страниц',body))
    put('archive-catalog.json',json.dumps(data,ensure_ascii=False,indent=2))
