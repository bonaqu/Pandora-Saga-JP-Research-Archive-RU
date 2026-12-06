"""Clean a local import without altering its raw originals. Static, offline preview only."""
import posixpath
import argparse, json, os, shutil, tempfile, time
from pathlib import Path
from bs4 import Comment
from import_common import *

CSP="default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; media-src 'self'; base-uri 'none'; form-action 'none'; connect-src 'none'; script-src 'none'; object-src 'none'; frame-src 'none'"
PLACEHOLDER='<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180" viewBox="0 0 320 180"><rect width="320" height="180" fill="#29251f"/><rect x="5" y="5" width="310" height="170" fill="none" stroke="#a78b57"/><path d="M142 67l18-14 18 14v25l-18 17-18-17z" fill="#806b47" stroke="#d4ba7d"/><text x="160" y="137" text-anchor="middle" fill="#e2c491" font-family="sans-serif" font-size="12">Изображение не сохранено</text></svg>'
# Reviewed 2009–2011 portal templates. The HTTP main.css captured in 2013
# has the same source bytes as its 2010 entry point, but resolves imports to
# different top/sub captures. Bind only these exact old templates to the
# already retained 2010 chain. This is not a general HTTP/HTTPS fallback.
OFFICIAL_2010_HTML = {
    '03475e8de1dc9354117ccc9ac880b87f8cfb04298cdf38029c6aef254d53ba97':'20110602160724',
    '04d25b3819c30290e68e865def42558b60267bd0d6264a11c81bb96da693a91b':'20101128042929',
    '0d4e1692f66576d39df826d711eec48f4686328ac8b6b566d9a88797b4a90c0e':'20101127204847',
    '1327fe7ca5df2ce866b189e819159a3b95fd320269fe654f03a4fda567364b36':'20110602160839',
    '13b7500d90e82d44854843a3dfbcac97b4a73ace7fa8b91fc2e1bff2d8211a3d':'20101128043051',
    '19daec485ae9827c4cba7fd02e3851030bdca0b77c03a1ebbcdfec21d37d197a':'20101127195029',
    '224805964a25c1ceee0a9fbb074ab1cad16dd9c6416499a0e243946701b6ccb9':'20101128043654',
    '4d508733cf4bca598b9bfe56226f94e9474240c94e443882a0a79f1db09cee57':'20101127192231',
    '5a893ff40238e65d7ac0f40f34726d7844d53d0153b87447ebc5d493cd1cda37':'20101128043253',
    '5fc14de0d9a96bb34ba191651a817c086a8ca6c8ef05b7c08c9cb9f8891875ec':'20101127191712',
    '615ae7a7cacd5af52b39d477720d0260b08e6ea4fc5894e847f04c5357749c74':'20090926222430',
    '6ab0f25b858a0fd7775e6dcc2e5d65c6ad1b1faf5284796acd40ac38966a8413':'20101128043129',
    '74689ab785a1375689bc255fd7160fe640444cb03f2f489f0c4eedeae72c4e14':'20101127201939',
    '75cad58e1cb9e1f58fd622ed261bdf4de6d35f565421d2375a1f667db9947e4a':'20101127211845',
    '7a5fb7632b05362edd57ea6155eaa057a86c056b99ff3e58964f65ae05a00088':'20110602160546',
    '809772019955982b63f7eacea6da7246f15eca8be6200db8c636ed3c84034a4b':'20101127200544',
    '86f1f4c7126c745171742028d0cb42cd9f7601813431f61c47d53bd73ffa930e':'20101127195936',
    '8a401a87f67ac5a6d4cd0d2ee427cc5d4bb693d80fb470075ed6ae1a0a39083d':'20110602160708',
    '9ae2a4916788534d96d150be9e1e446a8fe318c7b1b6226067373e6f2be6dc93':'20101128041103',
    'aa94bb7a0deb098dc4f1546a46bcfdc7d7efbf2274674da9c5c95c481898a560':'20101127205818',
    'acdc995b7de7d5c91f410b2440c50018b3889f23b4897c76584c28dcbf9959d7':'20101128041623',
    'adfc07e5282484af0af2f53b46bd9c871ef144090cb620f7164cd1c9b300b520':'20090505232242',
    'b8ee86f29a0e381cb4ac86be6ca36ce53757bdbba077c87f87c9c555807bfcb7':'20101128040617',
    'c85911601f849347de8c770dbcc7e50ac586c31a7bd5539a17372cf2f9c30de9':'20101127205250',
    'c9f28589e7b0d440a55658238b27ead976dd6906293446b08c790a59db1b72b1':'20101127192121',
    'ca7a93fa38bcaf578c933d2a6e0cdf998e6c68ebf9f78755d300e7fde514860d':'20101127195402',
    'dc6fdefa3b2067d6f36707ea7a1db4d7d05a0201054faf99e8405e1a7383e97b':'20101127211149',
    'f1e1ebb67df71234d976edb4c17ee939bee7f2197e0fb23f2d11c1a050c4c8a2':'20101127201317',
    'f4e2e9b72bad726706328ee96bf3b549cc2007f225035e0d45721f16f2cd25b6':'20110602160858',
    'f6634064b2adff642b42cd68ce3adea5638b1c35a035b745ab96be210cc2855d':'20101128043612',
}
OFFICIAL_LAYOUT_CSS = {
    'https://pandorasaga.com/img/main.css':('https://pandorasaga.com/img/main.css','20101127093447','2eae14e3451ece63777e60918b7fa95b168a3376ce4ef77a8a531b8c434af476'),
    'https://pandorasaga.com/img/top.css':('http://pandorasaga.com/img/top.css','20101127130411','6070c2b579112b87d867311c23262798efb8993938eff815a05d306ca6ce911c'),
    'https://pandorasaga.com/img/sub.css':('http://pandorasaga.com/img/sub.css','20101127130313','30c8b483e20db8b8c627e30d6f316a8be81df9f8d07c7cab35adec2d88a8b3ff'),
    'http://pandorasaga.com/img/main.css':('http://pandorasaga.com/img/main.css','20130501122600','2eae14e3451ece63777e60918b7fa95b168a3376ce4ef77a8a531b8c434af476'),
    'http://pandorasaga.com/img/top.css':('http://pandorasaga.com/img/top.css','20130507085351','4d9c27543db7f70edfaa54237f20b5772d9ef001b699d40388a088bd426f6d82'),
    'http://pandorasaga.com/img/sub.css':('http://pandorasaga.com/img/sub.css','20130507100030','05457b269e408a048302d07bc7f64a9fa153f93a6dd9dd366f0695492d7f3180'),
}
OFFICIAL_MAIN_HTTP = 'http://pandorasaga.com/img/main.css'
OFFICIAL_MAIN_2010 = 'https://pandorasaga.com/img/main.css'

def reviewed_official_stylesheet(raw,rec,records,soup):
    """Return one reviewed static binding; never alter a source capture."""
    expected_capture=OFFICIAL_2010_HTML.get(rec.get('sha256'))
    if (not expected_capture or rec.get('status')!='downloaded' or rec.get('format')!='html' or
        rec.get('timestamp')!=expected_capture or digest(raw)!=rec.get('sha256')):
        return None
    address=urlsplit(rec.get('actual',''))
    if address.scheme not in ('http','https') or address.netloc!='pandorasaga.com':
        return None
    if (len(soup.select('.all_bottom'))!=1 or len(soup.select('.all_shadow'))!=1 or
        len(soup.select('.all_shadow .main_body_base .sub_mainbox'))!=1 or
        soup.select_one('.body_shadow') is not None):
        return None
    links=[t for t in soup.find_all('link') if
           'stylesheet' in [str(v).lower() for v in (t.get('rel') or [])] and
           original(t.get('href',''),rec['actual'])==OFFICIAL_MAIN_HTTP]
    if len(links)!=1:
        return None
    for url,(actual,capture,raw_sha) in OFFICIAL_LAYOUT_CSS.items():
        resource=records.get(url,{})
        if (resource.get('status')!='downloaded' or resource.get('format')!='css' or
            resource.get('requested')!=url or resource.get('actual')!=actual or
            resource.get('timestamp')!=capture or resource.get('sha256')!=raw_sha or
            resource.get('clean')!='assets/'+key(url)+'.css' or resource.get('parseError')):
            return None
    selected=records[OFFICIAL_MAIN_2010]
    return {
        'binding':'reviewed-official-2010-layout',
        'originalUrl':OFFICIAL_MAIN_HTTP,
        'selectedUrl':OFFICIAL_MAIN_2010,
        'path':selected['clean'],
        'pageSha256':rec['sha256'],
        'pageCapture':rec['timestamp'],
        'stylesheetSha256':selected['sha256'],
        'stylesheetCapture':selected['timestamp'],
        'dependencyCaptures':[
            {'url':url,'actual':actual,'timestamp':capture,'sha256':raw_sha}
            for url,(actual,capture,raw_sha) in OFFICIAL_LAYOUT_CSS.items()
            if url.startswith('https:') and url!=OFFICIAL_MAIN_2010
        ],
    }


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
def clean_html(raw,rec,records,missing,shared=None,reused=None,shared_pages=None,linked_pages=None,stylesheet_bindings=None):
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
    reviewed_stylesheet=reviewed_official_stylesheet(raw,rec,records,soup)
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
            if (reviewed_stylesheet and t.name=='link' and k=='href' and
                'stylesheet' in t.get('rel',[]) and
                original(t[k],rec['actual'])==reviewed_stylesheet['originalUrl']):
                dest=relative(rec['clean'],reviewed_stylesheet['path'])
                if stylesheet_bindings is not None:stylesheet_bindings.append(dict(reviewed_stylesheet))
            else:dest=rewrite(t[k],kind)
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
        dest=safe_file(tmp,rec['clean']);dest.parent.mkdir(parents=True,exist_ok=True);missing=set();reused=set();linked_pages=set();stylesheet_bindings=[]
        if rec['format']=='html':
            text,enc=clean_html(raw,rec,records,missing,shared,reused,shared_pages,linked_pages,stylesheet_bindings);dest.write_text(text,encoding='utf-8')
        elif rec['format']=='css':
            text,enc=decode(raw,rec.get('charset'));dest.write_text(clean_css(text,rewriter(records,rec,missing,shared,reused)),encoding='utf-8')
        else:dest.write_bytes(raw)
        results.append({'url':url,'path':rec['clean'],'sha256':digest(dest.read_bytes()),'unresolvedLinks':sorted(missing),'sharedStaticLinks':sorted(reused),'sharedPageLinks':sorted(linked_pages)})
        if stylesheet_bindings:results[-1]['reviewedStylesheetBindings']=stylesheet_bindings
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
