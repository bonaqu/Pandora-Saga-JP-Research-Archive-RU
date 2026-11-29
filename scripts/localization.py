"""Publish only reviewed local Russian editions; no live translation or proxy."""
from pathlib import Path, PurePosixPath
from html.parser import HTMLParser
from urllib.parse import urlsplit
import json,re,shutil
class LocalDocument(HTMLParser):
    def __init__(self):
        super().__init__();self.ru=False;self.visible=[];self.inert=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='html':self.ru=a.get('lang')=='ru'
        assert tag not in ('script','iframe','object','embed','form','base'),tag
        assert not any(k.startswith('on') for k in a),tag
        if a.get('target'):
            assert tag=='a' and a['target']=='_top'
            assert re.fullmatch(r'\.\./\.\./(?:localized|pages)/[0-9]+\.html(?:#[A-Za-z0-9_-]+)?',a.get('href','')),a

        assert not (tag=='meta' and a.get('http-equiv','').lower()=='refresh')
        for k in ('href','src','poster','action','srcset'):
            if k in a:
                v=a[k] or ''
                assert k!='srcset','use explicit local images'
                u=urlsplit(v)
                assert not u.scheme and not u.netloc and not v.startswith('/'),v
        if tag in ('style','title'):self.inert+=1
    def handle_endtag(self,tag):
        if tag in ('style','title'):self.inert-=1
    def handle_data(self,data):
        if not self.inert:self.visible.append(data)

def load(root,rows):
    manifest=json.loads((root/'data/localized-pages.json').read_text(encoding='utf-8'))
    assert manifest['version']==1
    source={r['id']:r for r in rows};ready={}
    for entry in manifest['pages']:
        rid=entry['sourceId']
        assert rid in source and rid not in ready
        assert entry['originalUrl']==source[rid]['url']
        assert entry['review']=='full-ru-reviewed' and entry['permissionEvidence'].strip()
        assert entry['translationMethod']=='editorial'
        path=PurePosixPath(entry['file'])
        assert not path.is_absolute() and '..' not in path.parts and path.suffix=='.html'
        p=root/'localized-content'/path
        parser=LocalDocument();parser.feed(p.read_text(encoding='utf-8'))
        assert parser.ru and re.search('[А-Яа-яЁё]', ' '.join(parser.visible)),rid
        ready[rid]=entry
    return ready

def publish(root,out,ready,rows,put,page,esc):
    from library import site_groups
    for rid,e in ready.items():
        for name in [e['file']]+e.get('assets',[]):
            path=PurePosixPath(name)
            assert not path.is_absolute() and '..' not in path.parts and path.parts
            if name!=e['file']:assert path.suffix.lower() in ('.css','.png','.jpg','.jpeg','.gif','.webp','.avif','.woff','.woff2','.mp4','.webm','.ogg'),name
            src=root/'localized-content'/path
            dest=out/'local-content'/path
            assert src.resolve().is_relative_to((root/'localized-content').resolve())
            dest.parent.mkdir(parents=True,exist_ok=True)
            if name==e['file']:
                # Frame isolation prevents original CSS from altering the common header.
                raw=src.read_text(encoding='utf-8')
                csp='<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'self\' \'unsafe-inline\'; img-src \'self\'; font-src \'self\'; media-src \'self\'; base-uri \'none\'; form-action \'none\'">'
                raw,n=re.subn(r'<head(?:\s[^>]*)?>',lambda m:m.group(0)+csp,raw,count=1,flags=re.I)
                assert n==1,'local HTML requires head'
                dest.write_text(raw,encoding='utf-8')
            else:shutil.copyfile(src,dest)
    for (g,key,name),items in site_groups(rows).items():
        members=[r for r in items if r['id'] in ready]
        for r in members:
            rid=r['id'];e=ready[rid]
            menu=' · '.join('<a href="'+esc(x['id'])+'.html">'+esc(x['ru'])+'</a>' for x in members)
            credits=''
            for field,label in [('revisionUrl','Редакция источника'),('historyUrl','Авторы и история'),('licenseUrl','Лицензия')]:
                if e.get(field):
                    u=urlsplit(e[field])
                    assert u.scheme=='https' and u.hostname and not u.username and not u.password
                    credits+=' · <a target="_blank" rel="noopener noreferrer" href="'+esc(e[field])+'">'+label+'</a>'
            body='<p>'+esc(name)+' · '+menu+'</p><iframe class="local-edition" title="'+esc(r['ru'])+'" sandbox="allow-same-origin allow-top-navigation-by-user-activation" src="../local-content/'+esc(e['file'])+'"></iframe><p class="meta">Неофициальная русская редакция · Источник: '+esc(e['originalUrl'])+credits+'</p>'
            put('localized/'+rid+'.html',page(r['ru'],body,'../'))
    put('localization-index.json',json.dumps({'version':1,'pages':list(ready.values())},ensure_ascii=False,indent=2))
