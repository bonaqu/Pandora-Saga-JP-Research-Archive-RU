"""Clean a local import without altering its raw originals. Static, offline preview only."""
import argparse, json, os, shutil
from pathlib import Path
from bs4 import Comment
from import_common import *

CSP="default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; media-src 'self'; base-uri 'none'; form-action 'none'; connect-src 'none'; script-src 'none'; object-src 'none'; frame-src 'none'"
PLACEHOLDER='<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180" viewBox="0 0 320 180"><rect width="320" height="180" fill="#29251f"/><rect x="5" y="5" width="310" height="170" fill="none" stroke="#a78b57"/><path d="M142 67l18-14 18 14v25l-18 17-18-17z" fill="#806b47" stroke="#d4ba7d"/><text x="160" y="137" text-anchor="middle" fill="#e2c491" font-family="sans-serif" font-size="12">Изображение не сохранено</text></svg>'
def relative(src,dest):
    return os.path.relpath(dest,Path(src).parent).replace(os.sep,'/')
def rewriter(records,rec,missing):
    aliases={k:v for k,v in records.items()}
    for v in records.values():
        if v.get('actual'):aliases.setdefault(v['actual'],v)
    def rewrite(value,kind):
        if not isinstance(value,str):return None
        if value.startswith('#') and kind=='link':return value
        base=rec['actual'];u=original(value,base)
        dest=aliases.get(u,{})
        if dest.get('status')=='downloaded' and dest.get('clean') and not dest.get('parseError'):
            if kind=='link' and dest['format']!='html':return None
            if kind!='link' and dest['format']=='html':return None
            tail=urlsplit(value).fragment
            return relative(rec['clean'],dest['clean'])+('#'+tail if tail else '')
        if u:missing.add(u)
        return None
    return rewrite
def clean_css(text,rewrite):
    def sub(m):
        v=next(x for x in m.groups() if x is not None).strip()
        dest=rewrite(v,'asset')
        return 'url("'+(dest or '')+'")'
    text=CSS_URL.sub(sub,text)
    text=CSS_IMPORT.sub(lambda m:m[1]+'"'+(rewrite(m[3],'asset') or '')+'"',text)
    text=re.sub(r'@charset\s+["\'][^"\']+["\']\s*;', '',text,flags=re.I)
    return text
def clean_html(raw,rec,records,missing):
    soup,enc=parse(raw,rec.get('charset'))
    rewrite=rewriter(records,rec,missing)
    for t in list(soup.find_all(id=lambda x:x in ARCHIVE_IDS)):
        if t.parent is not None:t.decompose()
    for c in soup.find_all(string=lambda x:isinstance(x,Comment)):
        if re.search(r'FILE ARCHIVED ON|WAYBACK|playback timings|archive\.org',str(c),re.I):c.extract()
    for t in list(soup.find_all(['script','iframe','object','embed','base','applet','noscript'])):
        if t.name in ('iframe','object','embed','applet'):
            span=soup.new_tag('span');span['class']='archive-inactive';span.string='[Исторический активный блок отключён]';t.replace_with(span)
        else:t.decompose()
    for t in list(soup.find_all('meta')):
        if t.has_attr('charset') or t.get('http-equiv','').lower() in ('content-type','refresh','content-security-policy'):t.decompose()
    for t in soup.find_all('form'):
        t.name='div';t.attrs={k:v for k,v in t.attrs.items() if k in ('id','class','style')}
    for t in soup.find_all(['input','button','select','textarea']):t['disabled']='disabled'
    for t in list(soup.find_all(True)):
        for k in list(t.attrs):
            if k.startswith('on') or k in ('action','formaction','ping','target','srcdoc','integrity','nonce','autofocus'):del t[k]
        if t.name=='link' and not set(t.get('rel',[])) & {'stylesheet','icon','shortcut','apple-touch-icon'}:
            t.decompose();continue
        for k in ('href','src','poster','background'):
            if not t.has_attr(k):continue
            kind='link' if t.name=='a' and k=='href' else 'asset'
            dest=rewrite(t[k],kind)
            if dest:t[k]=dest
            elif t.name=='img' and k=='src':t[k]=relative(rec['clean'],'assets/missing.svg');t['data-archive-missing']='true'
            else:del t[k]
        # Old pages usually use src; retain only locally resolved srcset candidates.
        if t.has_attr('srcset'):
            candidates=[]
            for item in t['srcset'].split(','):
                fields=item.split()
                if fields:
                    dest=rewrite(fields[0],'asset')
                    if dest:candidates.append(' '.join([dest,*fields[1:]]))
            if candidates:t['srcset']=', '.join(candidates)
            else:del t['srcset']
        if t.has_attr('style'):t['style']=clean_css(t['style'],rewrite)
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
def clean_site(folder):
    m=json.loads((folder/'manifest.json').read_text(encoding='utf-8'));records=m['records']
    out=folder/'clean';tmp=folder/'clean-next'
    if tmp.exists():shutil.rmtree(tmp)
    tmp.mkdir();(tmp/'assets').mkdir()
    (tmp/'assets/missing.svg').write_text(PLACEHOLDER,encoding='utf-8')
    results=[]
    for url,rec in records.items():
        if rec.get('status')!='downloaded' or not rec.get('clean') or rec.get('parseError'):continue
        raw=safe_file(folder,rec['raw']).read_bytes()
        if digest(raw)!=rec['sha256']:raise ValueError('raw hash mismatch: '+url)
        dest=safe_file(tmp,rec['clean']);dest.parent.mkdir(parents=True,exist_ok=True);missing=set()
        if rec['format']=='html':
            text,enc=clean_html(raw,rec,records,missing);dest.write_text(text,encoding='utf-8')
        elif rec['format']=='css':
            text,enc=decode(raw,rec.get('charset'));dest.write_text(clean_css(text,rewriter(records,rec,missing)),encoding='utf-8')
        else:dest.write_bytes(raw)
        results.append({'url':url,'path':rec['clean'],'sha256':digest(dest.read_bytes()),'unresolvedLinks':sorted(missing)})
    (tmp/'clean-manifest.json').write_text(json.dumps({'version':1,'status':'cleaned-not-translated','files':results},ensure_ascii=False,indent=2),encoding='utf-8')
    if out.exists():shutil.rmtree(out)
    tmp.rename(out)
    print(folder.name,'cleaned',len(results),'files; not translated')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',nargs='?',default='raw_import');a=p.parse_args()
    root=Path(a.folder).resolve()
    folders=[root] if (root/'manifest.json').is_file() else sorted(x.parent for x in root.glob('*/manifest.json'))
    if not folders:raise SystemExit('No import manifest found')
    for folder in folders:clean_site(folder)
if __name__=='__main__':main()
