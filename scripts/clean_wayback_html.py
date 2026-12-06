"""Clean a local import without altering its raw originals. Static, offline preview only."""
import posixpath
import argparse, json, os, shutil, tempfile, time
from pathlib import Path
from bs4 import Comment
from import_common import *

CSP="default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; media-src 'self'; base-uri 'none'; form-action 'none'; connect-src 'none'; script-src 'none'; object-src 'none'; frame-src 'none'"
PLACEHOLDER='<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180" viewBox="0 0 320 180"><rect width="320" height="180" fill="#29251f"/><rect x="5" y="5" width="310" height="170" fill="none" stroke="#a78b57"/><path d="M142 67l18-14 18 14v25l-18 17-18-17z" fill="#806b47" stroke="#d4ba7d"/><text x="160" y="137" text-anchor="middle" fill="#e2c491" font-family="sans-serif" font-size="12">Изображение не сохранено</text></svg>'
def relative(src,dest):
    # Anchor both virtual ZIP paths, independent of the process working directory.
    root='/archive/scope/clean/'
    return posixpath.relpath(root+dest,root+posixpath.dirname(src))
def rewriter(records,rec,missing,shared=None,reused=None,shared_pages=None,linked_pages=None):
    aliases=dict(records)
    redirects={}
    for v in records.values():
        if v.get('actual') and v.get('status')=='downloaded':
            redirects.setdefault(v['actual'],[]).append(v)
    # A recorded request is authoritative. Ambiguous redirect aliases must
    # not silently choose another capture or a different historical version.
    for url, candidates in redirects.items():
        if len(candidates)==1:aliases.setdefault(url,candidates[0])
    def rewrite(value,kind):
        if not isinstance(value,str):return None
        if value.startswith('#') and kind=='link':return value
        base=rec['actual'];u=original(value,base)
        dest=aliases.get(u,{})
        if dest.get('status')=='downloaded' and dest.get('clean') and not dest.get('parseError'):
            if kind=='link' and dest['format'] not in ('html','image'):return None
            if kind!='link' and dest['format']=='html':return None
            tail=urlsplit(value).fragment
            return relative(rec['clean'],dest['clean'])+('#'+tail if tail else '')
        # A link may visit an exact, uniquely selected page already present in
        # this offline assembly. Do not treat it as an asset, follow redirects,
        # or replace a record owned by the current scope.
        if kind=='link' and u not in aliases and shared_pages and u in shared_pages:
            if linked_pages is not None:linked_pages.add(u)
            tail=urlsplit(value).fragment
            return relative(rec['clean'],shared_pages[u])+('#'+tail if tail else '')
        # Only exact shared static URL, never another scope's HTML or redirect.
        if kind!='link' and u not in aliases and shared and u in shared:
            dest=shared[u]
            if reused is not None:reused.add(u)
            tail=urlsplit(value).fragment
            return relative(rec['clean'],dest)+('#'+tail if tail else '')
        if u:missing.add(u)
        return None
    return rewrite
def clean_css(text,rewrite):
    context=None
    def sub(m):
        nonlocal context
        v=next(x for x in m.groups() if x is not None).strip()
        if raster_data_uri(v):
            # Keep original raster backgrounds, never data: stylesheets.
            # Preserve offsets while ignoring comment delimiters in @import.
            if context is None:context=re.sub(r'/\*.*?\*/',lambda c:' '*len(c[0]),text,flags=re.S)
            start=max(context.rfind(c,0,m.start()) for c in ';{}')+1
            dest=v if context[start:m.start()].strip().lower()!='@import' else ''
        else:dest=rewrite(v,'asset')
        return 'url("'+(dest or '')+'")'
    text=CSS_URL.sub(sub,text)
    text=CSS_IMPORT.sub(lambda m:m[1]+'"'+(rewrite(m[3],'asset') or '')+'"',text)
    text=re.sub(r'@charset\s+["\'][^"\']+["\']\s*;', '',text,flags=re.I)
    return text
def clean_html(raw,rec,records,missing,shared=None,reused=None,shared_pages=None,linked_pages=None):
    soup,enc=parse(raw,rec.get('charset'))
    rewrite=rewriter(records,rec,missing,shared,reused,shared_pages,linked_pages)
    # BeautifulSoup's html.parser may interpret a legacy XHTML Content-Type
    # declaration as a non-void meta element. Preserve its children rather
    # than deleting the rest of the head along with the declaration.
    for t in list(soup.find_all('meta')):
        if t.attrs is None or t.parent is None:continue
        if t.contents:
            for child in list(t.contents):t.insert_before(child.extract())
    # Mixed legacy HTML/XHTML can likewise nest the rest of the head inside
    # a void link element. Keep those siblings in source order before removing
    # unsupported links; their scripts and URLs still pass normal cleanup.
    for t in list(soup.find_all('link')):
        if t.attrs is None or t.parent is None:continue
        for child in reversed(list(t.contents)):t.insert_after(child.extract())
    for t in list(soup.find_all(id=lambda x:x in ARCHIVE_IDS)):
        if t.parent is not None:t.decompose()
    for c in soup.find_all(string=lambda x:isinstance(x,Comment)):
        if re.search(r'FILE ARCHIVED ON|WAYBACK|playback timings|archive\.org',str(c),re.I):c.extract()
    for t in list(soup.find_all(['script','iframe','object','embed','base','applet','noscript'])):
        if t.attrs is None or t.parent is None:continue
        if t.name in ('iframe','object','embed','applet'):
            span=soup.new_tag('span');span['class']='archive-inactive';span.string='[Исторический активный блок отключён]';t.replace_with(span)
        else:t.decompose()
    for t in list(soup.find_all('meta')):
        if t.attrs is None or t.parent is None:continue
        if t.has_attr('charset') or (t.get('http-equiv') or '').lower() in ('content-type','refresh','content-security-policy'):t.decompose()
    for t in soup.find_all('form'):
        t.name='div';t.attrs={k:v for k,v in t.attrs.items() if k in ('id','class','style')}
    for t in soup.find_all(['input','button','select','textarea']):t['disabled']='disabled'
    for t in list(soup.find_all(True)):
        if t.attrs is None or t.parent is None:continue
        for k in list(t.attrs):
            if k.startswith('on') or k in ('action','formaction','ping','target','srcdoc','integrity','nonce','autofocus'):del t[k]
        if t.name=='link':
            t['rel']=[value.lower() for value in (t.get('rel') or [])]
            if not set(t['rel']) & {'stylesheet','icon','shortcut','apple-touch-icon'}:
                t.decompose();continue
        for k in ('href','src','poster','background'):
            if not t.has_attr(k):continue
            kind='link' if t.name in ('a','area') and k=='href' else 'asset'
            dest=rewrite(t[k],kind)
            if dest:t[k]=dest
            elif t.name=='img' and k=='src':t[k]=relative(rec['clean'],'assets/missing.svg');t['data-archive-missing']='true'
            else:del t[k]
        # Old pages usually use src; retain only locally resolved srcset candidates.
        if t.has_attr('srcset'):
            candidates=[]
            for item in (t['srcset'] or '').split(','):
                fields=item.split()
                if fields:
                    dest=rewrite(fields[0],'asset')
                    if dest:candidates.append(' '.join([dest,*fields[1:]]))
            if candidates:t['srcset']=', '.join(candidates)
            else:del t['srcset']
        if t.has_attr('style'):t['style']=clean_css(t['style'] or '',rewrite)
        if t.name=='style':t.string=clean_css(t.get_text(),rewrite)
    if not soup.html:
        html=soup.new_tag('html');nodes=list(soup.contents)
        for t in nodes:html.append(t.extract())
        soup.append(html)
    if not soup.head:
        head=soup.new_tag('head');soup.html.insert(0,head)
    if not soup.body:
        body=soup.new_tag('body')
        for t in list(soup.html.contents):
            if t is not soup.head:body.append(t.extract())
        soup.html.append(body)
    meta=soup.new_tag('meta',charset='utf-8');soup.head.insert(0,meta)
    meta=soup.new_tag('meta');meta['http-equiv']='Content-Security-Policy';meta['content']=CSP;soup.head.insert(1,meta)
    footer=soup.new_tag('footer');footer['data-archive-credit']='true';footer.string='Первоисточник: '+rec['actual']+' · архивная дата: '+rec['timestamp']+' · локальный исходник, не перевод.'
    soup.body.append(footer)
    return str(soup),enc
def clean_site(folder,shared=None,shared_pages=None):
    m=json.loads((folder/'manifest.json').read_text(encoding='utf-8'));records=m['records']
    out=folder/'clean'
    # Never remove the previous clean directory before a replacement is ready.
    # Windows Explorer, antivirus, or an open browser may lock directories.
    tmp=Path(tempfile.mkdtemp(prefix='clean-stage-',dir=folder))
    (tmp/'assets').mkdir()
    (tmp/'assets/missing.svg').write_text(PLACEHOLDER,encoding='utf-8')
    results=[]
    for url,rec in records.items():
        if rec.get('status')!='downloaded' or not rec.get('clean') or rec.get('parseError'):continue
        raw=safe_file(folder,rec['raw']).read_bytes()
        if digest(raw)!=rec['sha256']:raise ValueError('raw hash mismatch: '+url)
        dest=safe_file(tmp,rec['clean']);dest.parent.mkdir(parents=True,exist_ok=True);missing=set();reused=set();linked_pages=set()
        if rec['format']=='html':
            text,enc=clean_html(raw,rec,records,missing,shared,reused,shared_pages,linked_pages);dest.write_text(text,encoding='utf-8')
        elif rec['format']=='css':
            text,enc=decode(raw,rec.get('charset'));dest.write_text(clean_css(text,rewriter(records,rec,missing,shared,reused)),encoding='utf-8')
        else:dest.write_bytes(raw)
        results.append({'url':url,'path':rec['clean'],'sha256':digest(dest.read_bytes()),'unresolvedLinks':sorted(missing),'sharedStaticLinks':sorted(reused),'sharedPageLinks':sorted(linked_pages)})
    (tmp/'clean-manifest.json').write_text(json.dumps({'version':1,'status':'cleaned-not-translated','files':results},ensure_ascii=False,indent=2),encoding='utf-8')
    # Keep translation packets independent of directory swaps. If an old
    # clean directory is locked, use the completed staging directory directly.
    # ZIP packaging maps it back to the canonical clean/ path.
    selected=tmp
    if not out.exists():
        for attempt in range(3):
            try:
                tmp.rename(out);selected=out;break
            except PermissionError:
                time.sleep(0.3*(attempt+1))
    else:
        # Update existing clean without renaming/deleting its directory.
        # Manifest is written last; a partially locked update is never selected.
        try:
            files=sorted(p for p in tmp.rglob('*') if p.is_file() and p.name!='clean-manifest.json')
            files.append(tmp/'clean-manifest.json')
            for src in files:
                dest=out/src.relative_to(tmp);dest.parent.mkdir(parents=True,exist_ok=True)
                for attempt in range(3):
                    try:
                        if dest.is_file() and digest(src.read_bytes())==digest(dest.read_bytes()):break
                        shutil.copyfile(src,dest);break
                    except PermissionError:
                        if attempt==2:raise
                        time.sleep(0.3*(attempt+1))
            selected=out
            try:shutil.rmtree(tmp)
            except OSError:pass
        except OSError as e:
            print(folder.name,'clean directory locked; complete alternate output retained:',tmp.name,str(e),flush=True)
    print(folder.name,'cleaned',len(results),'files; not translated')
    return selected
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',nargs='?',default='raw_import');a=p.parse_args()
    root=Path(a.folder).resolve()
    folders=[root] if (root/'manifest.json').is_file() else sorted(x.parent for x in root.glob('*/manifest.json'))
    if not folders:raise SystemExit('No import manifest found')
    failed=0
    for folder in folders:
        try:clean_site(folder)
        except Exception as e:
            failed+=1;print(folder.name,'cleanup failed; raw files preserved:',e,flush=True)
    if failed:print('Partial cleanup:',failed,'site(s) require review')
if __name__=='__main__':main()
