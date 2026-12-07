"""Build a navigable private review from assembled captures and verified editions.

No network, no Pages input. Original archives remain unchanged. The output
contains all cleaned HTML and assets, including explicitly unedited pages, so
relative navigation does not break when only some pages are translated.
"""
import argparse
import hashlib
import html
import io
import json
import posixpath
import re
import subprocess
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
from urllib.parse import urlsplit, unquote
from bs4 import BeautifulSoup
from assemble_wayback import member, file_hash, MAX_RECORD, MAX_TOTAL
from dom_translation import packet, apply, rebase_packet, nodes
from restore_editorial import restore
from seal_wayback import PIN, fingerprint
from import_common import key, css_refs, canonical_zip, raster_data_uri
from reviewed_editorial_corrections import correct_reviewed_legacy_packet, correct_reviewed_owner_terms
from export_editorial_overlays import SOURCE_ID, validate as validate_editorial
from static_official_header import load_header_bundle, insert_header, header_variant
from localized_official_headers import load_localized_headers, localized_header_asset, header_bytes
import official_2020_header as header_2020
import retained_official_styles as retained_styles
from static_official_media import load_media_bundle, insert_media
from localized_official_images import (load_image_bundle, prepare_image_derivatives, rewrite_official_images,
                                       advertising_asset)

ID = re.compile(r'[0-9a-f]{24}')
FOLDER = re.compile(r'editorial/batch-(' + SOURCE_ID + r')(?:-[a-z0-9-]+)?')
SCOPE = re.compile(r'raw_import/[a-zA-Z0-9._-]+/manifest\.json')
ASSET = re.compile(r'assets/(?:missing\.svg|[0-9a-f]{24}\.[a-zA-Z0-9]+)')
PAGE = re.compile(r'pages/[0-9a-f]{24}\.html')
IMAGE_LINK_SUFFIXES = ('.jpg','.jpeg','.png','.gif','.webp','.ico')
def sha(b):return hashlib.sha256(b).hexdigest()

def verified_packets(export, source_dir, cert, secret, stage):
    """Authenticate each exported overlay and recover the original ordered nodes."""
    if fingerprint(cert)!=PIN:raise ValueError('Wrong pinned recipient')
    result=defaultdict(list);report=[]
    with ZipFile(export) as outer:
        inner=member(outer,'editorial-recovery.zip',MAX_TOTAL) if outer.namelist()==['editorial-recovery.zip'] else None
        with ZipFile(io.BytesIO(inner)) if inner is not None else ZipFile(export) as z:
            index=json.loads(member(z,'index.json',MAX_RECORD))
            if index.get('status')!='encrypted-editorial-only' or index.get('version')!=1:
                raise ValueError('Invalid export index')
            names={'index.json'}
            for i,rec in enumerate(sorted(index['bundles'],key=lambda x:x['folder'])):
                folder='editorial/'+rec['folder'];match=FOLDER.fullmatch(folder)
                if not match or match[1]!=rec['sourceRun']:raise ValueError('Invalid overlay folder')
                mn=folder+'/manifest.json';cn=folder+'/editorial-packets.cms'
                if names.intersection((mn,cn)):raise ValueError('Duplicate overlay folder')
                names.update((mn,cn))
                raw=member(z,mn,MAX_RECORD);m=json.loads(raw)
                cipher=member(z,cn,32*1024*1024)
                if m['sourceRun']!=rec['sourceRun'] or m['recipientSha256']!=PIN or m['publicFullTranslationsAdded']!=0:
                    raise ValueError('Wrong overlay manifest')
                if sha(cipher)!=m['ciphertextSha256'] or sha(cipher)!=rec['ciphertextSha256'] or len(cipher)!=m['ciphertextBytes'] or len(cipher)!=rec['ciphertextBytes']:
                    raise ValueError('Damaged overlay ciphertext')
                if len(m['pages'])!=rec['pages'] or sum(p['nodes'] for p in m['pages'])!=rec['nodes']:
                    raise ValueError('Overlay index counts differ')
                validate_editorial(m,cipher,rec['sourceRun'])
                source=source_dir/(rec['sourceRun']+'.zip')
                if rec['sourceRun'].startswith('local-') and file_hash(source)!=rec['sourceRun'].removeprefix('local-'):
                    raise ValueError('Direct editorial source ZIP hash mismatch')
                d=stage/str(i);d.mkdir();mp=d/'manifest.json';mp.write_bytes(raw)
                cp=d/'overlay.cms';cp.write_bytes(cipher);clear=d/'overlay.zip'
                subprocess.run(['openssl','cms','-decrypt','-binary','-inform','DER','-in',str(cp),'-recip',str(cert),'-inkey',str(secret),'-out',str(clear)],check=True)
                n=restore(source,clear,mp,d/'verified')
                with ZipFile(clear) as ov,ZipFile(source) as src:
                    rows=[json.loads(member(ov,p['id']+'.json',MAX_RECORD)) for p in m['pages']] if m.get('format')=='ordered-ru-nodes-v1' else json.loads(member(ov,'translations.json',MAX_RECORD))['pages']
                    expected={p['id']:p for p in m['pages']}
                    for row in rows:
                        pid=row['id'];meta=expected[pid]
                        name=next(n for n in src.namelist() if n.startswith('raw_import/') and n.endswith('/clean/pages/'+pid+'.html'))
                        f=d/(pid+'.source.html');f.write_bytes(member(src,name,MAX_RECORD))
                        p=packet(f)
                        for j,(e,text) in enumerate(zip(p['entries'],row['ru'])):
                            e['ru']=text
                            if j in row.get('retainJapanese',[]):e['retainJapanese']=True
                        if 'additionalText' in row:
                            p['additionalText']=[dict(entry) for entry in row['additionalText']]
                        if 'additionalAttributes' in row:
                            p['additionalAttributes']=[dict(entry) for entry in row['additionalAttributes']]
                        if 'joinedLabels' in row:
                            p['joinedLabels']=[dict(group) for group in row['joinedLabels']]
                        result[pid].append((p,meta['rawSha256'],folder))
                report.append({'folder':folder,'pages':n,'nodes':rec['nodes']})
            if len(z.namelist())!=len(names) or set(z.namelist())!=names:
                raise ValueError('Unexpected export entries')
    return result,report

# Reviewed deletion-only cleaning change for one exact archived capture. The
# original editor packet includes 13 form/advertising nodes removed by assembly.
# Neither an unbound legacy packet nor another capture may use this exception.
PRUNED_CAPTURE = (
    'eff8383e8e5c1f63080c82502e312f4e023058d5326ff5cb1e69f3172d270be8',
    '7afb5a3c07024294a8c39eb87dee44807f508a0f3ec17800c8cfe64bda24e278',
    '82e31c0b62b769c050ffd30da845ca2341815c7dc57caf787be54f46f86d63d5',
)
PRUNED_IDS = frozenset((48,49,50,51,64,244,245,246,365,366,367,368,369))

# Reviewed page-title metadata for exact captures whose legacy void-link
# parsing discarded their head title. Body editions remain in encrypted
# packets. These bindings permit only one recovered title before the complete,
# unchanged ordered source sequence; they are not a general insertion rule.
REVIEWED_HEAD_TITLES = {'a81bee4de8680940eb0c5a76': {'rawSha256': '0b268528c05654f6e925982dbcbbe0a04fb1a3a5f28910f451272db6f0ae4af1',
                              'originalCleanSha256': '2e8771f8c4c4de0e7370ba4930a8410f083eb4d10e79877a269227215703d504',
                              'sourceTitleSha256': '3227f01fa08e746fe0685b46188cfe768abf33b0d206d59e48e96e2a593a0dbf',
                              'previousNodes': 69,
                              'title': 'Блог Тиби Мацуки'},
 '74cf487620e507b3cda6e9ad': {'rawSha256': '9ffc39a59e47647a6713969ff6601ef94d5795c66e252c6e4030800ffc7a55c0',
                              'originalCleanSha256': '33e2ce7f1c910274bae0915b2b0ad16b914118f75113884cadaeac4d31fd9e50',
                              'sourceTitleSha256': 'aeec5d1e7d79f11fe45794fd0786cab0c7dea8121cd7776265216c1aece0fbb8',
                              'previousNodes': 55,
                              'title': 'И сегодня отдыхаем без спешки'},
 '34cb349e13ffa8400a344d33': {'rawSha256': 'e30b0f0c759d196846e47f3d26476dd2b56e042ca32d3222b34b3c47e340f3ec',
                              'originalCleanSha256': 'f7c48b5d735117015d60c0026a02ebb507a1feabd42960a0eda353a9169a308d',
                              'sourceTitleSha256': '96c2cad2911c326d113d7ab11eaf8138b4f19480822628a56cf6efa9731f6101',
                              'previousNodes': 100,
                              'title': 'Доска объявлений DeathKnight'},
 '98145c679e2663889e587a24': {'rawSha256': '0edade2438b397cd0d36682d374e8ee86276863156715df207c119c1d0682cb9',
                              'originalCleanSha256': '81bf6266d11270a4894a65b94a8c78d389be2d43330ca3151da2009595a99624',
                              'sourceTitleSha256': '0944c7c7a015d7ec97ba125ad257253ef0bb8f36e7ec0fd5690a34efcd4f2acf',
                              'previousNodes': 256,
                              'title': '【Pandora Saga】Лето! Море! Экипировка на все случаи жизни! | Доска объявлений '
                                       'DeathKnight'},
 'c03d8f95efe0cc9c49372ddf': {'rawSha256': '15bf32743acbc6967a3152ec3804969a0ec4ba7c13f51d0ef590d43d2251153f',
                              'originalCleanSha256': '0ff75aba400befe83bf1c7e4e49181d9f3b5eacbe5f93b9bfb394019dc96d0df',
                              'sourceTitleSha256': 'f91758148ad718ce1db068f7b17273a339453f073fe2ac4dadb8dbef2630aefe',
                              'previousNodes': 443,
                              'title': '4Gamer.net — Pandora Saga [ПК]'},
 '26674b9eea3a87e05278bf80': {'rawSha256': 'c596b8af024013f09b543ee36013d5f6648782f638a00ceb5a9a70b9b2474163',
                              'originalCleanSha256': '1afe4232137223b0af5346fc92925cecb3e447ac55e84744d768c8496baa2920',
                              'sourceTitleSha256': '33703eef0f1c3515839ecad8a5518a0783e218b7907abbd590c2718975575701',
                              'previousNodes': 380,
                              'title': '4Gamer.net — Накануне состязания сильнейших кланов! Беседуем с продюсером о прошлом и '
                                       'будущем Pandora Saga (Pandora Saga)'},
 '6bf061f03f4cc94a6cabdd24': {'rawSha256': 'd17542a58393f3bc8f8dba41d5cf6a073815716c55121986193a46bc138a56b5',
                              'originalCleanSha256': '76b4ff5bd3bd9aae6323477b278a02ae42fcde0c09bb03acdade8572827773d0',
                              'sourceTitleSha256': 'bc3718b4bbeea407eeb104bf3b8c773542a0518897351408a9f67c061a5be270',
                              'previousNodes': 350,
                              'title': '4Gamer.net — Pandora Saga: открыт специальный сайт 1-го Pandora Japan Cup (Pandora '
                                       'Saga)'},
 'e62271bbc0219cdc7ebe8f11': {'rawSha256': '7ba682fecca7550c945930b1663786af323326e643fc3a367650cea85024ce2d',
                              'originalCleanSha256': 'b8692ab4da253a7eeb0e956e13edf7b3f5995f641ae2e47fe9729d199a4cbcac',
                              'sourceTitleSha256': '92049c5bc34a50c38e13dba4c16ab4a036dd2d1ea4c4e11ed26ca9e19ae784cd',
                              'previousNodes': 436,
                              'title': 'В Pandora Saga пройдут «Межклановые состязания» для определения сильнейшего клана '
                                       'каждого сервера — 4Gamer.net'}}

def rebase_reviewed_pruning(old,source,bound):
    if (bound,old.get('sha256'),file_hash(source))!=PRUNED_CAPTURE:
        raise ValueError('No matching reviewed cleaning projection')
    entries=old['entries']
    if len(entries)!=370 or any(e['id']!=i for i,e in enumerate(entries)):
        raise ValueError('Unexpected original ordered nodes')
    projected=[dict(e,id=i) for i,e in enumerate(e for e in entries if e['id'] not in PRUNED_IDS)]
    # The existing strict rebase verifies all remaining node identities and text.
    current=rebase_packet({**old,'entries':projected},source)
    if len(current['entries'])!=357:
        raise ValueError('Unexpected projected node count')
    return current

def rebase_reviewed_head_title(old,source,bound,page_id):
    evidence=REVIEWED_HEAD_TITLES.get(page_id)
    if (not evidence or bound!=evidence['rawSha256'] or
        old.get('sha256')!=evidence['originalCleanSha256'] or
        len(old.get('entries',[]))!=evidence['previousNodes']):
        raise ValueError('No matching reviewed head-title recovery')
    fresh=packet(source)
    doc=BeautifulSoup(source.read_bytes().decode('utf-8'),'html.parser')
    titles=doc.find_all('title');source_nodes=nodes(doc)
    if (len(titles)!=1 or titles[0].parent is not doc.head or len(titles[0].contents)!=1 or
        len(source_nodes)!=evidence['previousNodes']+1 or source_nodes[0][0]!='text' or
        source_nodes[0][1] is not titles[0].contents[0] or
        sha(source_nodes[0][3].encode('utf-8'))!=evidence['sourceTitleSha256']):
        raise ValueError('Recovered node is not the one reviewed head title')
    entries=old['entries']
    if any(entry['id']!=i for i,entry in enumerate(entries)):
        raise ValueError('Unexpected original ordered nodes')
    title={**fresh['entries'][0],'ru':evidence['title']}
    projected=[title,*[dict(entry,id=i+1) for i,entry in enumerate(entries)]]
    # Strict rebase still checks every source, kind, attribute and translation.
    current=rebase_packet({**old,'entries':projected},source)
    current['reviewedRecoveredHeadTitleNodes']=1
    return current

def choose(packets, source, raw_hash, double_cr=False, *, page_id=None):
    """Use only exact capture-bound cloud candidates; legacy text must match.
    Conflicting compatible translations are never picked silently.
    """
    matches=[]
    for old,bound,label in packets:
        if bound is not None and bound!=raw_hash:continue
        old=correct_reviewed_legacy_packet(old,page_id=page_id,raw_sha256=raw_hash,label=label)
        old=correct_reviewed_owner_terms(old,page_id=page_id,raw_sha256=raw_hash,label=label)
        used_double=False
        try:
            try:current=rebase_packet(old,source)
            except ValueError:
                try:current=rebase_reviewed_head_title(old,source,bound,page_id)
                except ValueError:
                    try:current=rebase_reviewed_pruning(old,source,bound)
                    except ValueError:
                        if not double_cr:continue
                        current=rebase_packet(old,source,allow_double_cr=True);used_double=True
        except ValueError:continue
        matches.append((current,used_double,label,old['sha256']!=current['sha256'],bound is not None))
    # Prefer authenticated cloud editions over legacy V7 if both match.
    if any(x[4] for x in matches):matches=[x for x in matches if x[4]]
    if not matches:return None,'no-compatible-edition'
    variants={(tuple((e['ru'],bool(e.get('retainJapanese'))) for e in x[0]['entries']),
               tuple(sorted((e['source'],e['occurrence'],e['ru']) for e in x[0].get('additionalText',[]))),
               tuple(sorted((e['tag'],e['attribute'],e['source'],e['occurrence'],e['ru']) for e in x[0].get('additionalAttributes',[]))),
               tuple(sorted(json.dumps(g,sort_keys=True,ensure_ascii=False) for g in x[0].get('joinedLabels',[]))))
              for x in matches}
    if len(variants)!=1:return None,'conflicting-compatible-editions'
    return min(matches,key=lambda x:(x[1],x[3],x[2])),'translated'

def visual_refs(data,path,is_css=False):
    """Report retained resource references, not browser rendering fidelity."""
    refs=[];stats={'imageElements':0,'placeholderImages':0,'stylesheetLinks':0,'emptyCssReferences':0,'inlineRasterReferences':0}
    def add(value,css=False):
        if not value:
            if css:stats['emptyCssReferences']+=1
            return
        if css and raster_data_uri(value):
            stats['inlineRasterReferences']+=1
            return
        ref=urlsplit(value)
        if ref.scheme or ref.netloc or ref.path.startswith('/'):
            raise ValueError('Unexpected external or absolute review asset reference')
        if ref.path:refs.append(posixpath.normpath(posixpath.join(posixpath.dirname(path),ref.path)))
    if is_css:
        for value in css_refs(data.decode('utf-8')):add(value,True)
    else:
        doc=BeautifulSoup(data,'html.parser')
        for t in doc.find_all(True):
            if t.name=='img':
                stats['imageElements']+=1
                if t.get('data-archive-missing')=='true' or t.get('src','').endswith('/missing.svg'):
                    stats['placeholderImages']+=1
            if t.name=='link' and 'stylesheet' in (t.get('rel') or []) and t.get('href'):
                stats['stylesheetLinks']+=1
            for attr in ('src','poster','background','href'):
                if attr not in t.attrs:continue
                # HTML navigation is audited separately. Full-size image
                # links are retained resources, including text-only wallpaper
                # links that do not contain an <img> thumbnail.
                if attr=='href' and t.name in ('a','area') and not urlsplit(t[attr]).path.lower().endswith(IMAGE_LINK_SUFFIXES):continue
                add(t[attr])
            for item in (t.get('srcset') or '').split(','):
                fields=item.split()
                if fields:add(fields[0])
            for value in css_refs(t.get('style') or ''):add(value,True)
            if t.name=='style':
                for value in css_refs(t.get_text()):add(value,True)
    return refs,stats

def fragment_info(data,path):
    """Ordinary HTML fragment navigation; do not invent missing anchor IDs."""
    doc=BeautifulSoup(data,'html.parser')
    anchors={str(t['id']) for t in doc.find_all(id=True)}
    named=[str(t['name']) for t in doc.select('a[name]')]
    anchors.update(named)
    # Match the viewer's unique, literal leading-hash fallback for malformed historical anchors.
    from collections import Counter
    anchors.update(name[1:] for name,count in Counter(named).items() if count==1 and name.startswith('#') and len(name)>1)
    links=[]
    for tag in doc.select('a[href],area[href]'):
        ref=urlsplit(tag['href'])
        if not ref.fragment:continue
        if ref.scheme or ref.netloc or ref.path.startswith('/'):
            raise ValueError('Unexpected external fragment navigation')
        if ref.path.lower().endswith(IMAGE_LINK_SUFFIXES):continue
        target=posixpath.normpath(posixpath.join(posixpath.dirname(path),ref.path)) if ref.path else path
        links.append((target,unquote(ref.fragment)))
    return anchors,links

def audit_fragments(info):
    result={'fragmentLinks':0,'resolvedFragments':0,'missingFragments':0,'textFragmentDirectives':0,'pagesWithMissingFragments':0}
    missing={}
    for page,(_,links) in sorted(info.items()):
        unresolved=[]
        for target,frag in links:
            result['fragmentLinks']+=1
            if ':~:' in frag:
                result['textFragmentDirectives']+=1
            elif target in info and (frag in info[target][0] or frag.lower()=='top'):
                result['resolvedFragments']+=1
            else:
                unresolved.append({'target':target,'fragment':frag})
                result['missingFragments']+=1
        if unresolved:missing[page]=unresolved
    result['pagesWithMissingFragments']=len(missing)
    return result,missing

def source_limit(record):
    """Explicit reviewed capture evidence, not inferred completeness of other pages."""
    if (record.get('requested')=='http://kamome.2ch.net/test/read.cgi/net/1311407571/' and
        record.get('sha256')=='963fe99be61cb37faa4a09e7e4cb92277ea858879850937a15e7ac13f21a728e'):
        return 'first-post-only-archive-gate'
    if (record.get('requested')=='http://eritto.blog25.fc2.com/' and
        record.get('sha256')=='aaeae179d7836c7d319d40ad5f770d0935019cafd64e215cd0d79c5d0fab2df3'):
        return 'password-gated-entry'
    if (record.get('requested')=='http://tsukivoice.blog66.fc2.com/blog-entry-204.html' and
        record.get('sha256')=='5be5ec98e164819fec2db669b40849e976c69faaff60fce8c656c45879a6b6b3'):
        return 'administrator-only-comment'
    if (record.get('requested') in {
        'https://pandorasaga.com/mypage/mileage_item_list.action',
        'https://pandorasaga.com/mypage/itembox_list.action',
        } and
        record.get('sha256')=='01fd406da3cd37cf43d2e64155e77482dbe01faec53184bc7cdffccc4b1698a4'):
        return 'login-required-snapshot'
    return None

def limit_label(row):
    reason=row.get('sourceLimit')
    return {'first-post-only-archive-gate':'Снимок содержит только первое сообщение и архивное ограничение доступа',
            'password-gated-entry':'В списке записей есть материал, закрытый паролем или доступный друзьям блога',
            'login-required-snapshot':'Сохранено только уведомление о необходимости входа, а не содержимое личного кабинета',
            'administrator-only-comment':'В снимке есть комментарий, доступный только администратору'}.get(reason,'Ограниченный снимок' if reason else '')

def edition_workload(rows):
    pending=[r for r in rows if r['status']!='translated']
    limited=[r for r in pending if r.get('sourceLimit')]
    limited_done=[r for r in rows if r['status']=='translated' and r.get('sourceLimit')]
    return {'sourceNodes':sum(r['sourceNodes'] for r in rows),
            'untranslatedNodes':sum(r['sourceNodes'] for r in pending),
            'untranslatedHtml':len(pending),
            'limitedUntranslatedHtml':len(limited),
            'limitedUntranslatedNodes':sum(r['sourceNodes'] for r in limited),
            'limitedTranslatedHtml':len(limited_done),
            'limitedTranslatedNodes':sum(r['sourceNodes'] for r in limited_done)}

def review_index(rows):
    """Static scope navigation with distinct text and visual coverage."""
    groups=defaultdict(list)
    for row in rows:groups[row['scope']].append(row)
    sections=[]
    pending=[r for r in rows if r['status']!='translated']
    queue=[]
    for row in sorted(pending,key=lambda r:(bool(r.get('sourceLimit')),r.get('sourceNodes',0),r['url'])):
        limit=' · '+html.escape(limit_label(row)) if row.get('sourceLimit') else ''
        queue.append('<li><a href="'+html.escape(row['path'],quote=True)+'">'+html.escape(row.get('title') or row['url'])+'</a><small>Узлов к переводу: '+str(row.get('sourceNodes',0))+' · Снимок: '+html.escape(row.get('capture','') or 'не указан')+limit+'</small></li>')
    queue_html='<details id="pending" open><summary>Без русской редакции — '+str(len(pending))+' HTML</summary><p>Сортировка по количеству доступных японских узлов; известные ограниченные снимки в конце. Число узлов не равно объёму всей исторической страницы.</p><ol>'+''.join(queue)+'</ol></details>'
    for scope,items in sorted(groups.items(),key=lambda x:(x[0]!='pandorasaga.com/',x[0])):
        done=sum(x['status']=='translated' for x in items)
        links=[]
        for row in sorted(items,key=lambda x:(x['status']!='translated',x['url'])):
            label={'translated':'Русская редакция','conflicting-compatible-editions':'Конфликт редакций'}.get(row['status'],'Японский исходник — редакция не применена')
            if row.get('sourceLimit') and row['status']=='translated':label='Русская редакция доступного текста — ограниченный снимок'
            v=row['visual']
            name=html.escape(row.get('title') or row['url'])
            url=html.escape(row['url'])
            links.append('<li><a href="'+html.escape(row['path'],quote=True)+'">'+name+'</a> <span class="status">'+label+'</span><small>'+url+' · Изображения без явной заглушки: '+str(v['imageElements']-v['placeholderImages'])+' / '+str(v['imageElements'])+' · Снимок: '+html.escape(row.get('capture','') or 'не указан')+' · Исходных японских узлов: '+str(row.get('sourceNodes',0))+(' · '+html.escape(limit_label(row)) if row.get('sourceLimit') else '')+(' · Отсутствующих фрагментов переходов: '+str(len(row['missingFragments'])) if row.get('missingFragments') else '')+'</small></li>')
        sections.append('<details'+(' open' if scope=='pandorasaga.com/' else '')+'><summary>'+html.escape(scope)+' — '+str(done)+' / '+str(len(items))+' HTML с редакцией</summary><ul>'+''.join(links)+'</ul></details>')
    done=sum(x['status']=='translated' for x in rows)
    return ('<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>Закрытая проверка Pandora Saga</title><style>body{font:16px/1.6 sans-serif;max-width:1000px;margin:2em auto;padding:0 1em;color:#20242a}details{border:1px solid #ccc;border-radius:8px;margin:.75em 0;padding:.6em 1em}summary{cursor:pointer;font-weight:bold}li{overflow-wrap:anywhere;margin:.7em 0}small{display:block;color:#555}.status{font-size:.85em;color:#4a4a4a}</style><h1>Закрытая проверка Pandora Saga</h1><p>Это индекс локальной проверки, не опубликованные копии. Русских редакций: '+str(done)+' / '+str(len(rows))+' HTML. Отсутствие заглушки не подтверждает полное восстановление оформления.</p><p><a href="#pending">К очереди редакций</a></p>'+queue_html+''.join(sections)+'</html>')

def verify_assembly_input(source_dir, inp):
    name=inp['file'];local=re.fullmatch(r'local-static-([0-9a-f]{64})\.zip',name)
    direct=re.fullmatch(r'local-([0-9a-f]{64})\.zip',name)
    if not (re.fullmatch(r'\d+\.zip',name) or local or direct):
        raise ValueError('Unrecognized assembly source package')
    path=source_dir/name
    if file_hash(path)!=inp['sha256']:
        raise ValueError('Assembly source package mismatch')
    if direct:
        # Direct captures are addressed by the complete ZIP hash. The assembly
        # has already verified the raw inventory; they are not cloud run IDs.
        if inp['sha256']!=direct[1]:
            raise ValueError('Direct assembly source identity mismatch')
        return
    if not local:return
    # Local static packages are a separate, explicitly named provenance class,
    # never treated as authenticated cloud runs or used as editorial sources.
    with ZipFile(path) as z:
        prefix='raw_import/pandorasaga.com-local-static/'
        mp=prefix+'manifest.json';pn='local-static-provenance.json'
        prov=json.loads(member(z,pn,MAX_RECORD));m=json.loads(member(z,mp,MAX_RECORD))
        if (prov.get('version')!=1 or prov.get('status')!='private-local-static-supplement' or
            prov.get('sourceSha256')!=local[1] or prov.get('sourceScope') not in ('pandorasaga.com','pandorasaga.com/') or
            prov.get('targetScope')!='pandorasaga.com/' or
            not re.fullmatch(r'[0-9a-f]{64}',prov.get('baseAssemblySha256','')) or
            m.get('version')!=1 or m.get('scope')!='pandorasaga.com/'):
            raise ValueError('Invalid local static provenance')
        selected=prov['selected'];records=m['records'];urls=[r['url'] for r in selected]
        if not urls or len(set(urls))!=len(urls) or set(urls)!=set(records):
            raise ValueError('Local static inventory mismatch')
        expected={mp,pn};sizes=0;counts=defaultdict(int)
        for row in selected:
            u=row['url'];r=records[u];stamp=r.get('timestamp','');fmt=r.get('format')
            rawname='raw/'+key(u)+'.bin';full=prefix+rawname
            if (fmt not in ('image','css') or r.get('status')!='downloaded' or
                urlsplit(u).netloc!='pandorasaga.com' or urlsplit(u).scheme not in ('http','https') or
                r.get('requested')!=u or r.get('actual')!=u or r.get('raw')!=rawname or
                not re.fullmatch(r'\d{14}',stamp) or r.get('replay')!='https://web.archive.org/web/'+stamp+'id_/'+u or
                any(row.get(k)!=r.get(k) for k in ('timestamp','sha256','format','bytes'))):
                raise ValueError('Invalid local static capture')
            raw=member(z,full,MAX_RECORD)
            if sha(raw)!=r['sha256'] or len(raw)!=r['bytes']:
                raise ValueError('Local static capture hash mismatch')
            expected.add(full);sizes+=len(raw);counts[fmt]+=1
        if len(z.namelist())!=len(expected) or set(z.namelist())!=expected or sizes!=prov['rawBytes'] or sizes>MAX_TOTAL:
            raise ValueError('Unexpected local static package entries')
        if any(prov['counts'].get(k,0)!=counts[k] for k in ('image','css')):
            raise ValueError('Local static count mismatch')

def build(assembly,source_dir,export,cert,secret,output,legacy=None,double_cr=(),official_header=None,official_media=None,official_images=None,official_header_localization=None,official_header_2020=None,official_style_baseline=None):
    if output.exists():raise ValueError('Use a new private ZIP output')
    if any(not ID.fullmatch(x) for x in double_cr):raise ValueError('Invalid reviewed ID')
    header_bundle=load_header_bundle(official_header) if official_header else None
    if official_header_localization and not header_bundle:
        raise ValueError('Header localization requires its verified original header bundle')
    localized_headers=load_localized_headers(official_header_localization,header_bundle) if official_header_localization else None
    latest_header=header_2020.load_bundle(official_header_2020) if official_header_2020 else None
    media_bundle=load_media_bundle(official_media) if official_media else None
    image_bundle=load_image_bundle(official_images) if official_images else None
    with TemporaryDirectory(prefix='private-review-') as td:
        stage=Path(td);packets,bundles=verified_packets(export,source_dir,cert,secret,stage)
        if legacy:
            with ZipFile(legacy) as z:
                for n in z.namelist():
                    if re.search(r'/translation-packets/[0-9a-f]{24}\.json$',n):
                        packets[Path(n).stem].append((json.loads(member(z,n,MAX_RECORD)),None,'legacy'))
        rows=[];total=0;links=[];asset_refs=[];asset_paths=set();css_empty=0;css_inline=0;fragment_data={};derived_assets={};derived_data={}
        with ZipFile(assembly) as z,ZipFile(stage/'review.zip','w',ZIP_DEFLATED) as out:
            ar=json.loads(member(z,'raw_import/assembly-report.json',MAX_RECORD))
            for inp in ar['inputs']:
                verify_assembly_input(source_dir,inp)
            image_plan=prepare_image_derivatives(z,image_bundle) if image_bundle else None
            style_plan=retained_styles.prepare(z,official_style_baseline,image_plan)
            pages_by_url={};page_captures={};page_actual_urls={};ambiguous_urls=set();assets_by_url={};ambiguous_assets=set()
            if header_bundle or media_bundle or latest_header:
                for manifest_name in sorted(z.namelist()):
                    if not SCOPE.fullmatch(manifest_name):continue
                    manifest=json.loads(member(z,manifest_name,MAX_RECORD))
                    if manifest.get('scope')!='pandorasaga.com/':continue
                    page_prefix=manifest_name.rsplit('/',1)[0]+'/clean/'
                    clean=json.loads(member(z,page_prefix+'clean-manifest.json',MAX_RECORD))
                    source_records={r['clean']:r for r in manifest['records'].values() if r.get('clean')}
                    for entry in clean['files']:
                        if media_bundle and ASSET.fullmatch(entry['path']):
                            original=source_records.get(entry['path'],{})
                            if original.get('format')=='image' and original.get('status')=='downloaded' and original.get('actual')==entry['url']:
                                url=entry['url'];asset={'path':page_prefix+entry['path'],'url':url,'sha256':entry['sha256'],'capture':original.get('timestamp')}
                                if url in assets_by_url and assets_by_url[url]!=asset:ambiguous_assets.add(url)
                                else:assets_by_url[url]=asset
                        if not PAGE.fullmatch(entry['path']):continue
                        url,path=entry['url'],page_prefix+entry['path']
                        if url in pages_by_url and pages_by_url[url]!=path:ambiguous_urls.add(url)
                        else:
                            pages_by_url[url]=path
                            page_captures[url]=source_records.get(entry['path'],{}).get('timestamp')
                            page_actual_urls[url]=source_records.get(entry['path'],{}).get('actual')
                # Keep an explicit blocked key so a scheme fallback cannot
                # replace an ambiguous exact destination.
                for url in ambiguous_urls:pages_by_url[url]=None;page_captures.pop(url,None);page_actual_urls.pop(url,None)
                for url in ambiguous_assets:assets_by_url.pop(url,None)
            for n in sorted(z.namelist()):
                if not SCOPE.fullmatch(n):continue
                m=json.loads(member(z,n,MAX_RECORD));prefix=n.rsplit('/',1)[0]+'/clean/'
                records={r['clean']:r for r in m['records'].values() if r.get('clean')}
                cm=json.loads(member(z,prefix+'clean-manifest.json',MAX_RECORD))
                seen=set()
                for r in cm['files']:
                    p=r['path']
                    if p in seen or not (PAGE.fullmatch(p) or ASSET.fullmatch(p)) or p not in records:
                        raise ValueError('Unexpected clean manifest path')
                    seen.add(p);data=member(z,prefix+p,MAX_RECORD)
                    if sha(data)!=r['sha256']:raise ValueError('Clean member hash mismatch')
                    if PAGE.fullmatch(p):
                        pid=Path(p).stem;src=stage/'source.html';src.write_bytes(data)
                        match,status=choose(packets[pid],src,records[p]['sha256'],pid in double_cr,page_id=pid)
                        row={'path':prefix+p,'url':r['url'],'status':status,'sourceSha256':sha(data),'nodes':0,'sourceNodes':len(packet(src)['entries']),'capture':records[p].get('timestamp','')}
                        if r.get('navigationFallbacks'):row['navigationFallbacks']=r['navigationFallbacks']
                        if r.get('staticGalleryLinks'):row['staticGalleryLinks']=r['staticGalleryLinks']
                        if r.get('staticPopupLinks'):row['staticPopupLinks']=r['staticPopupLinks']
                        limit=source_limit(records[p])
                        if limit:row['sourceLimit']=limit
                        if match:
                            pack,used,label,changed,_=match
                            dest=stage/'translated.html';apply(src,pack,dest);data=dest.read_bytes()
                            row.update(nodes=len(pack['entries']),edition=label,changedSourceHash=changed,reviewedDoubleCr=used)
                            if pack.get('additionalText'):
                                row['additionalTextNodes']=len(pack['additionalText'])
                            if pack.get('additionalAttributes'):
                                row['additionalAttributeNodes']=len(pack['additionalAttributes'])
                            if pack.get('joinedLabels'):
                                row['joinedLabelGroups']=len(pack['joinedLabels'])
                                row['joinedLabelContinuationNodes']=sum(len(g['ids'])-1 for g in pack['joinedLabels'])
                            if pack.get('reviewedRecoveredHeadTitleNodes'):
                                row['reviewedRecoveredHeadTitleNodes']=pack['reviewedRecoveredHeadTitleNodes']
                            if (records[p]['sha256']==PRUNED_CAPTURE[0] and row['sourceSha256']==PRUNED_CAPTURE[2] and label=='editorial/batch-46380381746-slmoon-launch'):
                                row['reviewedPrunedNodes']=len(PRUNED_IDS)
                        fragment_data[row['path']]=fragment_info(data,row['path'])
                        if fragment_data[row['path']]!=fragment_info(src.read_bytes(),row['path']):
                            raise ValueError('Edition changed source fragment navigation')
                        if header_bundle or media_bundle or latest_header:
                            raw=member(z,n.rsplit('/',1)[0]+'/'+records[p]['raw'],MAX_RECORD)
                        if header_bundle:
                            variant=header_variant(raw,records[p],m.get('scope'))
                            localized_asset=localized_header_asset(prefix,variant,localized_headers)
                            data,header_info,asset=insert_header(data,raw,records[p],m.get('scope'),row['path'],pages_by_url,header_bundle,page_captures,page_actual_urls,localized_asset)
                            if header_info:
                                row['derivedHeader']=header_info;derived_assets[asset['path']]=asset
                                derived_data[asset['path']]=header_bytes(asset,header_bundle,localized_headers)
                        if latest_header:
                            data,latest_info,latest_asset=header_2020.insert_header(data,raw,records[p],m.get('scope'),row['path'],pages_by_url,latest_header,page_captures,page_actual_urls)
                            if latest_info:
                                row['derivedHeader2020']=latest_info;derived_assets[latest_asset['path']]=latest_asset
                                derived_data[latest_asset['path']]=header_2020.image_bytes(latest_header)
                        if media_bundle:
                            advertising=advertising_asset(prefix,image_bundle) if m.get('scope')=='pandorasaga.com/' else None
                            options={'advertising':advertising} if advertising else {}
                            data,media_info=insert_media(data,raw,records[p],m.get('scope'),row['path'],pages_by_url,assets_by_url,media_bundle,**options)
                            if media_info:row['derivedMedia']=media_info
                            placeholder=(media_info or {}).get('carousel',{}).get('placeholderArtwork')
                            if placeholder:
                                if placeholder!=advertising:raise ValueError('Unverified advertising placeholder insertion')
                                derived_assets[placeholder['path']]=placeholder
                                derived_data[placeholder['path']]=image_bundle['files'][image_bundle['advertising']['image']['file']]
                        if style_plan:
                            data,style_info=retained_styles.rewrite_page(data,m.get('scope'),row['path'],style_plan)
                            if style_info:
                                row['retainedOfficialStyles']=style_info
                                for path in style_info['assetPaths']:
                                    derived_assets[path]=style_plan['assets'][path];derived_data[path]=style_plan['data'][path]
                                for path in style_info['localizedAssetPaths']:
                                    derived_assets[path]=image_plan['assets'][path];derived_data[path]=image_plan['data'][path]
                        if image_plan:
                            data,image_info=rewrite_official_images(data,m.get('scope'),row['path'],image_plan)
                            if image_info:
                                row['derivedImageLocalization']=image_info
                                for path in image_info['assetPaths']:
                                    derived_assets[path]=image_plan['assets'][path];derived_data[path]=image_plan['data'][path]
                        row['outputSha256']=sha(data);rows.append(row)
                        refs,visual=visual_refs(data,row['path']);asset_refs.extend(refs);row['visual']=visual
                        row['scope']=m.get('scope') or urlsplit(row['url']).netloc
                        doc=BeautifulSoup(data,'html.parser')
                        row['title']=doc.title.get_text(' ',strip=True) if doc.title else ''
                        for a in BeautifulSoup(data,'html.parser').select('a[href],area[href]'):
                            ref=urlsplit(a['href'])
                            if not ref.path:continue
                            if ref.scheme or ref.netloc or ref.path.startswith('/'):
                                raise ValueError('Unexpected external or absolute review navigation')
                            if ref.path.lower().endswith(IMAGE_LINK_SUFFIXES):continue
                            links.append(posixpath.normpath(posixpath.join(posixpath.dirname(row['path']),ref.path)))
                    else:
                        asset_paths.add(prefix+p)
                        if p.endswith('.css'):
                            refs,visual=visual_refs(data,prefix+p,True);asset_refs.extend(refs);css_empty+=visual['emptyCssReferences'];css_inline+=visual['inlineRasterReferences']
                    total+=len(data)
                    if total>MAX_TOTAL:raise ValueError('Review size limit')
                    out.writestr(prefix+p,data)
                asset_paths.add(prefix+'assets/missing.svg')
                if 'assets/missing.svg' not in seen:
                    out.writestr(prefix+'assets/missing.svg',member(z,prefix+'assets/missing.svg',MAX_RECORD))
            for path,asset in sorted(derived_assets.items()):
                if path in asset_paths:raise ValueError('Derived presentation collides with an original asset')
                data=derived_data[path];total+=len(data)
                if total>MAX_TOTAL:raise ValueError('Review size limit')
                if path.endswith('.css'):
                    refs,visual=visual_refs(data,path,True);asset_refs.extend(refs);css_empty+=visual['emptyCssReferences'];css_inline+=visual['inlineRasterReferences']
                out.writestr(path,data);asset_paths.add(path)
            if len(rows)!=ar['cleanedHtml']:raise ValueError('Assembly page total mismatch')
            targets={r['path'] for r in rows}
            missing=sum(x not in targets for x in links)
            if missing:raise ValueError('Local review HTML targets missing: '+str(missing))
            missing_assets=sum(x not in asset_paths for x in asset_refs)
            if missing_assets:raise ValueError('Local review asset targets missing: '+str(missing_assets))
            visuals={k:sum(r['visual'][k] for r in rows) for k in ('imageElements','placeholderImages','stylesheetLinks','emptyCssReferences','inlineRasterReferences')}
            visuals.update(localAssetReferences=len(asset_refs),missingLocalAssetTargets=missing_assets,pagesWithPlaceholders=sum(r['visual']['placeholderImages']>0 for r in rows),emptyCssReferences=visuals['emptyCssReferences']+css_empty,inlineRasterReferences=visuals['inlineRasterReferences']+css_inline)
            report={'version':1,'visual':visuals,'status':'private-review-only','assemblySha256':file_hash(assembly),'bundles':bundles,'pages':rows,'navigation':{'localHtmlLinks':len(links),'missingLocalHtmlTargets':missing,'conflictingEditions':sum(r['status']=='conflicting-compatible-editions' for r in rows)}}
            gallery_links=sum(len(r.get('staticGalleryLinks',[])) for r in rows)
            if gallery_links:report['navigation']['staticGalleryImageLinks']=gallery_links
            popup_links=sum(len(r.get('staticPopupLinks',[])) for r in rows)
            if popup_links:report['navigation']['staticPopupPageLinks']=popup_links
            if header_bundle:
                headers=[r['derivedHeader'] for r in rows if r.get('derivedHeader')]
                derived_links=sum(h['localLinks'] for h in headers)
                report['derivedAssets']=[derived_assets[path] for path in sorted(derived_assets)]
                report['derivedHeader']={'kind':'static-rendered-frame','bundleSha256':header_bundle['sha256'],'pages':len(headers),'addedRussianLabels':sum(h['addedRussianLabels'] for h in headers),'unavailableLinks':sum(h['unavailableLinks'] for h in headers)}
                if localized_headers:
                    localized_count=sum(h.get('imageLocalized',False) for h in headers)
                    report['derivedHeader'].update(localizationBundleSha256=localized_headers['sha256'],
                        reviewedLocalizedImages=len(localized_headers['headers']),localizedPages=localized_count,
                        kind='localized-header-image' if headers and localized_count==len(headers) else
                             'mixed-static-and-localized-headers' if localized_count else 'static-rendered-frame')
                report['navigation'].update(originalLocalHtmlLinks=len(links)-derived_links,derivedLocalHtmlLinks=derived_links)
            if latest_header:
                headers=[r['derivedHeader2020'] for r in rows if r.get('derivedHeader2020')]
                derived_links=sum(h['localLinks'] for h in headers)
                report['derivedAssets']=[derived_assets[path] for path in sorted(derived_assets)]
                report['derivedHeader2020']={'kind':header_2020.KIND,'variant':'2020',
                    'sourceBundleSha256':latest_header['source']['sha256'],'localizationBundleSha256':latest_header['sha256'],
                    'reviewedLocalizedImages':1,'pages':len(headers),'localizedPages':len(headers),
                    'addedRussianLabels':sum(h['addedRussianLabels'] for h in headers),
                    'unavailableLinks':sum(h['unavailableLinks'] for h in headers),
                    'accountActionsDisabled':sum(h['accountActionsDisabled'] for h in headers),
                    'externalActionsDisabled':sum(h['externalActionsDisabled'] for h in headers)}
                all_derived=report['navigation'].get('derivedLocalHtmlLinks',0)+derived_links
                report['navigation'].update(originalLocalHtmlLinks=len(links)-all_derived,derivedLocalHtmlLinks=all_derived)
            if style_plan:
                styled=[r['retainedOfficialStyles'] for r in rows if r.get('retainedOfficialStyles')]
                report['derivedAssets']=[derived_assets[path] for path in sorted(derived_assets)]
                report['retainedOfficialStyles']={'baselineAssemblySha256':style_plan['baselineAssemblySha256'],
                    'baselineVariant':style_plan['baselineVariant'],'pages':len(styled),
                    'derivedCssAssets':sum(a['kind']==retained_styles.KIND for a in derived_assets.values()),
                    'localizedDependencyAssets':len({p for r in styled for p in r['localizedAssetPaths']}),
                    'sourceCapturesChanged':False,'htmlTextChanged':False}
            if media_bundle:
                media=[r['derivedMedia'] for r in rows if r.get('derivedMedia')]
                carousels=[m['carousel'] for m in media if m.get('carousel')]
                report['derivedMedia']={'kind':'static-html-from-archived-data','bundleSha256':media_bundle['sha256'],
                    'backgroundPages':sum('background' in m for m in media),'carouselNotices':len(carousels),
                    'addedRussianLabels':sum(m['addedRussianLabels'] for m in media),'retainedCarouselArtwork':0}
                report['navigation'].update(derivedFragmentLinks=sum(c['fragments']['links'] for c in carousels),
                    derivedFragmentTargets=sum(c['fragments']['targets'] for c in carousels),missingDerivedFragments=sum(c['fragments']['missing'] for c in carousels))
            if image_bundle:
                localized=[r['derivedImageLocalization'] for r in rows if r.get('derivedImageLocalization')]
                report['derivedAssets']=[derived_assets[path] for path in sorted(derived_assets)]
                report['derivedImageLocalization']={'kind':'localized-official-images','bundleSha256':image_bundle['sha256'],
                    'reviewedImages':len(image_bundle['images']),'pages':len(localized),
                    'rewrittenReferences':sum(r['rewrittenReferences'] for r in localized),
                    'localizedImages':sum(a['kind']=='localized-image' for a in derived_assets.values()),
                    'derivedCss':sum(a['kind']=='localized-official-css' for a in derived_assets.values()),
                    'advertisingPlaceholders':sum(a['kind']=='editorial-ad-placeholder' for a in derived_assets.values()),
                    'htmlTextChanged':False}
            fragments,missing_fragments=audit_fragments(fragment_data)
            report['navigation'].update(fragments)
            for row in rows:
                if row['path'] in missing_fragments:row['missingFragments']=missing_fragments[row['path']]
            report['workload']=edition_workload(rows)
            out.writestr('review-manifest.json',json.dumps(report,ensure_ascii=False,indent=2))
            # Keep review navigation separate from the archived pages.
            out.writestr('OPEN-PRIVATE-REVIEW.html',review_index(rows))
        with ZipFile(stage/'review.zip') as z:
            if z.testzip() is not None:raise ValueError('Review archive damaged')
        canonical_zip(stage/'review.zip',stage/'canonical.zip')
        with output.open('xb') as f, (stage/'canonical.zip').open('rb') as src:
            import shutil
            shutil.copyfileobj(src,f)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('assembly','source-dir','export','cert','secret','output'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--legacy',type=Path);p.add_argument('--reviewed-double-cr',action='append',default=[])
    p.add_argument('--official-header',type=Path,help='Verified source and static-render provenance bundle; original SWF scripts are never executed')
    p.add_argument('--official-media',type=Path,help='Verified official background/carousel source data; historical scripts are never executed')
    p.add_argument('--official-images',type=Path,help='Verified text-only official image localizations and optional explicitly editorial advertising artwork')
    p.add_argument('--official-header-localization',type=Path,help='Verified Russian lettering inside pinned static header images')
    p.add_argument('--official-header-2020',type=Path,help='Optional verified 900x300 final-era Russian header; legacy header bundles remain separate')
    p.add_argument('--official-style-baseline',type=Path,help='Exact retained R50 assembly for unchanged legacy HTML stylesheet context')
    a=p.parse_args()
    r=build(a.assembly,a.source_dir,a.export,a.cert,a.secret,a.output,a.legacy,a.reviewed_double_cr,a.official_header,a.official_media,a.official_images,a.official_header_localization,a.official_header_2020,a.official_style_baseline)
    done=[x for x in r['pages'] if x['status']=='translated']
    print(json.dumps({'pages':len(r['pages']),'translated':len(done),'nodes':sum(x['nodes'] for x in done),'changedSourceHash':sum(x['changedSourceHash'] for x in done),'reviewedDoubleCr':sum(x['reviewedDoubleCr'] for x in done),'bundles':len(r['bundles'])}))
if __name__=='__main__':main()
