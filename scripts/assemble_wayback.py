"""Assemble previously authenticated private Wayback source ZIPs offline.

The order of arguments is explicit snapshot preference. No original ZIP is
changed; same-scope records are joined, and alternate captures are listed.
Bounded links can reuse exact, unambiguous resources already in the assembly.
The generated package is private review material, never a Pages input.
"""
import argparse
import hashlib
import json
import posixpath
import re
import shutil
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit, unquote
from zipfile import ZipFile, ZIP_DEFLATED
from import_common import classify, digest, key, original, excluded_source, excluded_source_host, parse, canonical_zip
from cloud_wayback import known_private, unrelated_game_asset, relevant, MIXED_BLOG_SCOPES, ZOOME_HOSTS
from import_wayback import recover

MAX_RECORD = 10 * 1024 * 1024
MAX_TOTAL = 256 * 1024 * 1024
MANIFEST = re.compile(r'raw_import/[^/]+/manifest\.json')
FORMATS = {'html','image','css','font','script','svg-inert'}

def file_hash(path):
    h = hashlib.sha256()
    with path.open('rb') as src:
        for chunk in iter(lambda: src.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()

def member(z, name, limit):
    rows = [i for i in z.infolist() if i.filename == name]
    if len(rows) != 1 or rows[0].file_size > limit:
        raise ValueError('Missing, duplicate or oversized member: ' + name)
    return z.read(rows[0])

# Reviewed exact common FC2 platform resources, not blog-account media.
# Other resource addresses require separate evidence before adding a rule.
SHARED_STATIC = {
    'http://blog-imgs-61.fc2.com/t/e/s/test0006/fc2_bottom_bnr_close.png':'image',
    'https://static.fc2.com/css_cn/common/headbar/120710style.css':'css',
    'http://static.fc2.com/css_cn/common/headbar/120710style.css':'css',
    'http://static.fc2.com/image/headbar/sh_fc2blogheadbar_logo.png':'image',
}

# The old broad scope contains this one Wiki home page; later captures use
# its precise account scope. Keep page paths/IDs stable and connect only the
# reviewed layout resources. This is not a platform-wide Wiki sharing rule.
LEGACY_WIKI_STATIC = {
    'http://image02.wiki.livedoor.jp/css/usr/common.css':'css',
    'http://image01.wiki.livedoor.jp/b/u/bandaidyu/site.css?2-3':'css',
    'http://static.wiki.livedoor.jp/img/usr_second/common/header_status_all.gif':'image',
}

def fc2_blog_scope(scope):
    return re.fullmatch(r'[a-zA-Z0-9-]+\.blog[0-9]*\.fc2\.com/',scope) is not None

def shared_static_assets(groups):
    """Reuse reviewed platform assets and unambiguous exact-document assets.

    Never resolve HTML, scripts, scheme variants, redirects or ambiguous bytes.
    Paths are relative to the recipient scope's canonical clean directory.
    """
    candidates=defaultdict(list)
    for scope,(folder,records) in groups.items():
        if not fc2_blog_scope(scope):continue
        for url,rec in records.items():
            if (url in SHARED_STATIC and rec.get('actual')==url and
                rec.get('format')==SHARED_STATIC[url] and rec.get('status')=='downloaded' and
                rec.get('clean') and not rec.get('parseError')):
                candidates[url].append((scope,folder,rec))
    by_folder={};provenance={}
    for scope,(folder,records) in groups.items():
        if not fc2_blog_scope(scope):continue
        shared={}
        for url,rows in candidates.items():
            if url in records or len({r['sha256'] for _,_,r in rows})!=1:continue
            source,owner,rec=sorted(rows,key=lambda x:x[0])[0]
            if source==scope:continue
            shared[url]=posixpath.relpath((owner/'clean'/rec['clean']).as_posix(),(folder/'clean').as_posix())
            provenance[(scope,url)]={'sourceScope':source,'url':url,'sha256':rec['sha256'],'timestamp':rec['timestamp'],'path':shared[url]}
        if shared:by_folder[folder]=shared

    legacy_scope='wiki.livedoor.jp/'
    source_scope='wiki.livedoor.jp/bandaidyu/'
    home='http://wiki.livedoor.jp/bandaidyu/'
    if legacy_scope in groups and source_scope in groups:
        folder,records=groups[legacy_scope]
        owner,source_records=groups[source_scope]
        pages={u:r for u,r in records.items() if r.get('format')=='html'}
        page=pages.get(home,{})
        if (set(pages)=={home} and page.get('actual')==home and
            page.get('status')=='downloaded' and page.get('clean') and not page.get('parseError')):
            for url,fmt in LEGACY_WIKI_STATIC.items():
                rec=source_records.get(url,{})
                # Require the one reviewed owner, even if a different scope
                # has identical bytes. Never replace a legacy scope record.
                owners=[scope for scope,(_,rows) in groups.items() if url in rows]
                if (url in records or owners!=[source_scope] or rec.get('actual')!=url or
                    rec.get('format')!=fmt or rec.get('status')!='downloaded' or
                    not rec.get('clean') or rec.get('parseError')):continue
                dest=posixpath.relpath((owner/'clean'/rec['clean']).as_posix(),(folder/'clean').as_posix())
                by_folder.setdefault(folder,{})[url]=dest
                provenance[(legacy_scope,url)]={'sourceScope':source_scope,'url':url,'sha256':rec['sha256'],'timestamp':rec['timestamp'],'path':dest}

    # Older captures can put one document in a directory scope, while later
    # captures put its resources in that exact document's scope. Link those
    # records without moving the HTML or changing its stable path/ID. Account
    # and directory scopes remain subject to the reviewed rules above.
    owners=defaultdict(list);actual_owners=defaultdict(list)
    for scope,(_,records) in groups.items():
        for url,rec in records.items():
            owners[url].append(scope)
            if rec.get('actual'):actual_owners[rec['actual']].append((scope,url))
    for scope,(folder,records) in groups.items():
        pages={u:r for u,r in records.items() if r.get('format')=='html'}
        if len(pages)!=1 or not scope.endswith('/'):continue
        page_url,page=next(iter(pages.items()))
        page_parts=urlsplit(page_url);directory=urlsplit('https://'+scope)
        page_path=unquote(page_parts.path);directory_path=unquote(directory.path)
        source_scope=page_parts.netloc+page_parts.path
        if (page_parts.scheme not in ('http','https') or page_parts.query or page_parts.fragment or
            page_parts.path.endswith('/') or directory.query or directory.fragment or
            page_parts.hostname!=directory.hostname or not page_parts.path.startswith(directory.path) or
            page_path!=posixpath.normpath(page_path) or
            posixpath.normpath(directory_path)!=(directory_path.rstrip('/') or '/') or
            not page_path.startswith(directory_path) or
            source_scope not in groups or source_scope==scope or owners[page_url]!=[scope] or
            actual_owners[page_url]!=[(scope,page_url)] or
            page.get('actual')!=page_url or page.get('status')!='downloaded' or
            not page.get('clean') or page.get('parseError')):continue
        owner,source_records=groups[source_scope]
        if any(r.get('format')=='html' for r in source_records.values()):continue
        for url,rec in source_records.items():
            # assemble() already verified raw SHA/size and actual payload type.
            # A second owner is ambiguous even when its bytes happen to match.
            if (url in records or owners[url]!=[source_scope] or actual_owners[url]!=[(source_scope,url)] or rec.get('actual')!=url or
                rec.get('format') not in ('css','image','font') or rec.get('status')!='downloaded' or
                not rec.get('clean') or rec.get('parseError')):continue
            dest=posixpath.relpath((owner/'clean'/rec['clean']).as_posix(),(folder/'clean').as_posix())
            by_folder.setdefault(folder,{})[url]=dest
            provenance[(scope,url)]={'sourceScope':source_scope,'url':url,'sha256':rec['sha256'],'timestamp':rec['timestamp'],'path':dest,'binding':'exact-document-scope'}
    return by_folder,provenance

def shared_html_pages(groups):
    """Link exact pages already selected in other scopes of this assembly.

    This does not fetch another URL or copy its content into a different site.
    A target must be a single non-redirected HTML record; ambiguous selected
    targets and records already owned by the referring scope remain untouched.
    """
    candidates=defaultdict(list)
    for scope,(folder,records) in groups.items():
        for url,rec in records.items():
            if (rec.get('actual')==url and rec.get('format')=='html' and
                rec.get('status')=='downloaded' and rec.get('clean') and
                not rec.get('parseError')):
                candidates[url].append((scope,folder,rec))
    by_folder={};provenance={}
    for scope,(folder,records) in groups.items():
        shared={}
        for url,rows in candidates.items():
            if url in records or len(rows)!=1:continue
            source,owner,rec=rows[0]
            if source==scope:continue
            shared[url]=posixpath.relpath((owner/'clean'/rec['clean']).as_posix(),(folder/'clean').as_posix())
            provenance[(scope,url)]={'sourceScope':source,'url':url,'sha256':rec['sha256'],'timestamp':rec['timestamp'],'path':shared[url]}
        if shared:by_folder[folder]=shared
    return by_folder,provenance

def assemble(inputs, output):
    inputs = [p.resolve() for p in inputs]
    if not inputs or len(set(inputs)) != len(inputs) or output.exists():
        raise ValueError('Use distinct input archives and a new output file')
    report = {'version':1, 'status':'private-review-not-translated', 'selection':'first input wins; exact scope and requested URL; alternate captures remain in input ZIPs',
              'inputs':[], 'conflicts':[], 'duplicates':0, 'excluded':0, 'selected':[], 'rawBytesChecked':0}
    groups = {}
    baseline = {}
    with TemporaryDirectory(prefix='wayback-assemble-') as td:
        root = Path(td)/'raw_import'
        root.mkdir()
        for path in inputs:
            source = file_hash(path)
            report['inputs'].append({'file':path.name,'sha256':source})
            with ZipFile(path) as z:
                manifests = sorted(i.filename for i in z.infolist() if MANIFEST.fullmatch(i.filename))
                if not manifests or len(set(manifests)) != len(manifests):
                    raise ValueError('Missing or duplicate site manifests')
                for name in manifests:
                    m = json.loads(member(z,name,MAX_RECORD))
                    scope = m['scope']
                    if m.get('version') != 1 or not isinstance(scope,str) or not scope or not isinstance(m['records'],dict):
                        raise ValueError('Invalid source manifest')
                    prefix = name.rsplit('/',1)[0] + '/'
                    old_missing = {}
                    cm = prefix+'clean/clean-manifest.json'
                    if cm in z.namelist():
                        old_missing = {r['url']:len(set(r['unresolvedLinks'])) for r in json.loads(member(z,cm,MAX_RECORD))['files']}
                    for url, rec in m['records'].items():
                        if rec.get('status') != 'downloaded':
                            continue
                        actual = rec['actual']
                        if excluded_source_host(scope.split('/',1)[0]) or any(excluded_source(u) or known_private(u) or unrelated_game_asset(u) for u in (url,actual)):
                            report['excluded'] += 1
                            continue
                        if original(url)!=url or original(actual)!=actual or rec.get('requested')!=url:
                            raise ValueError('Invalid URL identity')
                        if not re.fullmatch(r'\d{14}',rec['timestamp']) or rec['format'] not in FORMATS:
                            raise ValueError('Invalid capture metadata')
                        raw_name = 'raw/'+key(url)+'.bin'
                        if rec['raw'] != raw_name:
                            raise ValueError('Unexpected raw member path')
                        raw = member(z,prefix+raw_name,MAX_RECORD)
                        report['rawBytesChecked'] += len(raw)
                        if report['rawBytesChecked'] > MAX_TOTAL:
                            raise ValueError('Raw byte budget exceeded')
                        if digest(raw)!=rec['sha256'] or len(raw)!=rec['bytes']:
                            raise ValueError('Source capture integrity mismatch')
                        fmt, ext = classify(raw,rec['mime'],actual,'page' if rec['format']=='html' else 'asset')
                        if fmt!=rec['format'] or not ext:
                            raise ValueError('Source format mismatch')
                        if fmt=='html' and (scope in MIXED_BLOG_SCOPES or scope.split('/',1)[0] in ZOOME_HOSTS):
                            soup,_=parse(raw,rec.get('charset'))
                            if not relevant(soup,actual,False):
                                report['excluded']+=1
                                report.setdefault('excludedMixedTopicCaptures',[]).append({'scope':scope,'url':url,'sha256':rec['sha256'],'timestamp':rec['timestamp'],'inputSha256':source})
                                continue
                        if scope not in groups:
                            folder = root/(re.sub(r'[^a-zA-Z0-9._-]+','-',scope)[:70]+'-'+key(scope)[:8])
                            folder.mkdir()
                            (folder/'raw').mkdir()
                            groups[scope] = (folder,{})
                        folder, records = groups[scope]
                        provenance = {'scope':scope,'url':url,'actual':actual,'timestamp':rec['timestamp'],'sha256':rec['sha256'],'inputSha256':source}
                        if url in records:
                            prev=records[url]
                            if (prev['sha256'],prev['timestamp'],prev['actual'])==(rec['sha256'],rec['timestamp'],actual):
                                report['duplicates']+=1
                            else:
                                report['conflicts'].append(provenance)
                            continue
                        clean = ('pages/' if fmt=='html' else 'assets/')+key(url)+ext if fmt in ('html','css','image','font') else None
                        records[url] = {**rec,'raw':raw_name,'clean':clean}
                        (folder/raw_name).write_bytes(raw)
                        report['selected'].append(provenance)
                        if fmt=='html' and url in old_missing:
                            baseline[(scope,url)]=old_missing[url]
        if not groups:
            raise ValueError('No eligible source records')
        for scope,(folder,records) in groups.items():
            (folder/'manifest.json').write_text(json.dumps({'version':1,'scope':scope,'records':records},ensure_ascii=False,indent=2),encoding='utf-8')
        archive = Path(td)/'assembled.zip'
        shared,shared_provenance=shared_static_assets(groups)
        pages,page_provenance=shared_html_pages(groups)
        results = recover(root,archive,shared_by_folder=shared,shared_pages_by_folder=pages)
        if any(r['status']!='cleaned' for r in results):
            raise ValueError('Combined cleanup failed; originals unchanged')
        report['formats'] = dict(Counter(r['format'] for _,records in groups.values() for r in records.values()))
        report['scopes'] = len(groups)
        report['cleanedHtml'] = sum(r['pages'] for r in results)
        report['linkComparison'] = []
        report['sharedStaticReferences']=[]
        report['sharedPageReferences']=[]
        report['reviewedStylesheetBindings']=[]
        report['navigationFallbackReferences']=[]
        report['staticGalleryReferences']=[]
        report['staticPopupReferences']=[]
        with ZipFile(archive) as z:
            for scope,(folder,records) in groups.items():
                manifest = json.loads(member(z,'raw_import/'+folder.name+'/clean/clean-manifest.json',MAX_RECORD))
                for row in manifest['files']:
                    for binding in row.get('staticGalleryLinks',[]):
                        report['staticGalleryReferences'].append({'scope':scope,'referencedBy':row['url'],**binding})
                    for binding in row.get('staticPopupLinks',[]):
                        report['staticPopupReferences'].append({'scope':scope,'referencedBy':row['url'],**binding})
                    for binding in row.get('navigationFallbacks',[]):
                        report['navigationFallbackReferences'].append({'scope':scope,'referencedBy':row['url'],**binding})
                    for binding in row.get('reviewedStylesheetBindings',[]):
                        report['reviewedStylesheetBindings'].append({'scope':scope,'referencedBy':row['url'],**binding})
                    for url in row.get('sharedStaticLinks',[]):
                        report['sharedStaticReferences'].append({'scope':scope,'referencedBy':row['url'],**shared_provenance[(scope,url)]})
                    for url in row.get('sharedPageLinks',[]):
                        report['sharedPageReferences'].append({'scope':scope,'referencedBy':row['url'],**page_provenance[(scope,url)]})
                    identity=(scope,row['url'])
                    if identity in baseline:
                        report['linkComparison'].append({'scope':scope,'url':row['url'],'before':baseline[identity],'after':len(set(row['unresolvedLinks']))})
        with ZipFile(archive,'a',ZIP_DEFLATED) as z:
            z.writestr('raw_import/assembly-report.json',json.dumps(report,ensure_ascii=False,indent=2))
        with ZipFile(archive) as z:
            if z.testzip() is not None:
                raise ValueError('Combined ZIP integrity failure')
        canonical=Path(td)/'canonical.zip'
        canonical_zip(archive,canonical)
        with output.open('xb') as dst, canonical.open('rb') as src:
            shutil.copyfileobj(src,dst)
    return report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs',nargs='+',type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args = parser.parse_args()
    report=assemble(args.inputs,args.output)
    print(json.dumps({k:report[k] for k in ('formats','scopes','cleanedHtml','duplicates','excluded','rawBytesChecked')},ensure_ascii=False))
if __name__=='__main__':
    main()
