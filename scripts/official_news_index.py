"""Public navigation metadata only; no decrypted pages or images."""
from collections import defaultdict
from datetime import date
import re
from import_common import official_news_route

def news_id(url):
    return url.rsplit('=',1)[-1] if official_news_route(url)=='detail' else ''

def validated_index(doc):
    if (set(doc)!={'version','status','verifiedReviewSha256s','sourceEvidenceSha256','sourceInputPackagesChecked','sourceEditionsVerified','articles'}
            or type(doc['version']) is not int or doc['version']!=1 or doc['status']!='source-verified-public-news-metadata'
            or not re.fullmatch(r'[a-f0-9]{64}',doc['sourceEvidenceSha256'])):
        raise ValueError('Invalid public news index')
    hashes=doc['verifiedReviewSha256s']
    if not isinstance(hashes,list) or not hashes or len(set(hashes))!=len(hashes) or any(not re.fullmatch(r'[a-f0-9]{64}',h) for h in hashes):
        raise ValueError('Invalid news review binding')
    if type(doc['sourceInputPackagesChecked']) is not int or doc['sourceInputPackagesChecked']<1 or type(doc['sourceEditionsVerified']) is not int:
        raise ValueError('Invalid news source evidence counts')
    out={};ids=set()
    for a in doc['articles']:
        if set(a)!={'newsId','date','title','editions'} or not re.fullmatch(r'[1-9]\d{0,9}',a['newsId']) or a['newsId'] in out:
            raise ValueError('Invalid or duplicate news ID')
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',a['date']) or not 2007<=date.fromisoformat(a['date']).year<=2020:
            raise ValueError('Invalid publication date')
        title=a['title']
        if not isinstance(title,str) or not title.strip() or len(title)>240 or any(ord(c)<32 for c in title):
            raise ValueError('Invalid news title')
        if not isinstance(a['editions'],list) or not a['editions']:raise ValueError('Missing source editions')
        for e in a['editions']:
            if set(e)!={'id','url','capture'} or news_id(e['url'])!=a['newsId'] or not re.fullmatch(r'[a-f0-9]{24}',e['id']) or e['id'] in ids or not re.fullmatch(r'\d{14}',e['capture']) or a['date'].replace('-','')>e['capture'][:8]:
                raise ValueError('Invalid news edition identity')
            ids.add(e['id'])
        out[a['newsId']]=a
    if len(ids)!=doc['sourceEditionsVerified']:raise ValueError('News evidence count mismatch')
    return out

def news_rows(catalog,doc):
    verified=validated_index(doc)
    groups=defaultdict(list)
    for row in catalog['pages']:
        if row['scope']!='pandorasaga.com/' or row.get('limited') or row['status']!='translated':continue
        ident=news_id(row.get('officialRoute',''))
        if ident:groups[ident].append(row)
    bound=catalog['reviewSha256'] in doc['verifiedReviewSha256s']
    if bound:
        actual={(ident,r['id'],r['officialRoute'],r['capture']) for ident,rows in groups.items() for r in rows}
        expected={(ident,e['id'],e['url'],e['capture']) for ident,a in verified.items() for e in a['editions']}
        if actual!=expected:raise ValueError('Public news metadata does not match bound catalog')
    result=[]
    for ident,rows in groups.items():
        rows.sort(key=lambda r:(r['capture'],r['id']),reverse=True)
        a=verified.get(ident) if bound else None
        result.append({'newsId':ident,'date':a['date'] if a else '',
            'title':a['title'] if a else 'Новость №'+ident,
            'editions':rows})
    return result

def render_news_index(catalog,doc,put,page,esc):
    rows=news_rows(catalog,doc)
    dated=[r for r in rows if r['date']]
    unknown=[r for r in rows if not r['date']]
    for oldest,path in ((False,'archive-news.html'),(True,'archive-news-oldest.html')):
        body='<p><a href="archive-catalog.html">← Указатель архива</a> · <a href="private-review.html">Открыть архив</a></p>'
        body+='<p>Хронологический указатель сохранённых официальных новостей. Даты проверены по исходным заголовкам, не по времени архивного снимка. Содержание остаётся в зашифрованном архиве и открывается прежним ключом. Порядок внутри одного дня условный.</p>'
        body+='<p><strong>'+str(len(rows))+' новостей · '+str(sum(len(r['editions']) for r in rows))+' редакций · '+str(len(dated))+' подтверждённых дат</strong></p>'
        body+='<p>Порядок: '+('сначала старые · <a href="archive-news.html">Сначала новые</a>' if oldest else 'сначала новые · <a href="archive-news-oldest.html">Сначала старые</a>')+'</p>'
        years=sorted({r['date'][:4] for r in dated},reverse=not oldest)
        if years:body+='<p>'+' · '.join('<a href="#year-'+year+'">'+year+'</a>' for year in years)+'</p>'
        def entry(r):
            chosen,*alternate=r['editions']
            key=r['newsId'];published=r['date']
            header=('<time datetime="'+esc(published)+'">'+esc('.'.join(reversed(published.split('-'))))+'</time> · ') if published else 'Дата публикации не проверена · '
            text='<article class="archive-catalog-entry" data-news-id="'+esc(key)+'"><h3><a href="private-review.html#page='+esc(chosen['id'])+'">'+esc(r['title'])+'</a></h3>'
            text+='<p class="meta">'+header+'№ '+esc(key)+'</p>'
            if alternate:
                text+='<details><summary>Другие сохранённые редакции</summary><ul>'+''.join('<li><a href="private-review.html#page='+esc(e['id'])+'">Снимок '+esc(e['capture'][6:8]+'.'+e['capture'][4:6]+'.'+e['capture'][:4])+' · '+esc(e['officialRoute'].split(':',1)[0].upper())+'</a></li>' for e in alternate)+'</ul></details>'
            return text+'</article>'
        for year in years:
            body+='<section id="year-'+year+'"><h2>'+year+'</h2>'+''.join(entry(r) for r in sorted((r for r in dated if r['date'].startswith(year)),key=lambda r:(r['date'],int(r['newsId'])),reverse=not oldest))+'</section>'
        if unknown:body+='<section><h2>Дата публикации не проверена</h2>'+''.join(entry(r) for r in sorted(unknown,key=lambda r:int(r['newsId'])))+'</section>'
        put(path,page('Новости официального Pandora Saga',body))
