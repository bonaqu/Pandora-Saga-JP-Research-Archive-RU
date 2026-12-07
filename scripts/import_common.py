"""Shared URL, encoding and path handling for private local archive imports."""
import base64, binascii, hashlib, re
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, urljoin, urldefrag, quote
from bs4 import BeautifulSoup, UnicodeDammit

ARCHIVE = 'web.archive.org'
EXCLUDED_SOURCE_DOMAINS = frozenset({'wikiwiki.jp'})
def excluded_source_host(host):
    host=(host or '').lower().rstrip('.')
    return any(host==d or host.endswith('.'+d) for d in EXCLUDED_SOURCE_DOMAINS)
def excluded_source(url):
    return excluded_source_host(urlsplit(url).hostname)
REPLAY = re.compile(r'^/web/(\d{4,14})(?:[a-z_]+)?/(https?://.+)$', re.I)
JP = re.compile(r'[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f]')
CSS_URL = re.compile(r'''url\(\s*(?:"([^"]*)"|'([^']*)'|([^)]*?))\s*\)''', re.I)
CSS_IMPORT = re.compile(r'''(@import\s+)(["'])(.*?)\2''', re.I)
ARCHIVE_IDS = {'wm-ipp','wm-ipp-base','wm-ipp-print','wm-ipp-inside','wm-capinfo','wm-ipp-depot'}
ARCHIVE_SCRIPT = re.compile(r'(?:wombat|bundle-playback|analytics|athena|ruffle|archive_analytics|wayback-toolbar)', re.I)
BLOCK = re.compile(r'(?:^|[/_.?&=-])(?:login|logout|register|regist|payment|purchase|delete|passwd|password|serial_input|update|inquiry|contact|captcha|download)(?:$|[/_.?&=-])', re.I)
IMAGE_SUFFIXES = {'.png','.jpg','.jpeg','.gif','.ico','.webp','.avif'}
ASSET_SUFFIXES = IMAGE_SUFFIXES | {'.css','.js','.woff','.woff2','.ttf','.svg'}
MAX_INLINE_RASTER = 1024 * 1024
RASTER_DATA = re.compile(r'data:image/(png|jpeg|gif|webp);base64,([A-Za-z0-9+/]+={0,2})')
def raster_data_uri(value):
    """Return the type and bytes of a bounded, canonical raster data URI.

    Signatures and declared types must agree. This is not a full image decode;
    the private asset audit decodes retained inline images with Pillow too.
    SVG, HTML, other MIME parameters and noncanonical base64 are not accepted.
    """
    if not isinstance(value,str) or len(value)>40+4*((MAX_INLINE_RASTER+2)//3):return None
    match=RASTER_DATA.fullmatch(value)
    if not match or len(match[2])>4*((MAX_INLINE_RASTER+2)//3):return None
    try:raw=base64.b64decode(match[2],validate=True)
    except (ValueError,binascii.Error):return None
    if len(raw)>MAX_INLINE_RASTER or base64.b64encode(raw).decode('ascii')!=match[2]:return None
    fmt=match[1]
    signatures={'png':raw.startswith(b'\x89PNG\r\n\x1a\n'),
                'jpeg':raw.startswith(b'\xff\xd8\xff'),
                'gif':raw.startswith((b'GIF87a',b'GIF89a')),
                'webp':len(raw)>=12 and raw.startswith(b'RIFF') and raw[8:12]==b'WEBP'}
    return (fmt,raw) if signatures[fmt] else None
def web_url(url):
    try:
        u=urlsplit(url)
        if u.scheme not in ('http','https') or not u.hostname or u.username or u.password:return None
        if u.port not in (None,80,443):return None
    except ValueError:return None
    host=u.hostname.lower()
    return urlunsplit((u.scheme.lower(),host,u.path or '/',u.query,''))
def original(url,base=None):
    if not url:return None
    v=url.strip()
    if v.startswith('//web.archive.org/'):v='https:'+v
    if v.startswith('/web/'):v='https://web.archive.org'+v
    if v.startswith('http://web.archive.org/') or v.startswith('https://web.archive.org/'):
        m=REPLAY.match(urlsplit(v).path+('?' + urlsplit(v).query if urlsplit(v).query else ''))
        return web_url(m[2]) if m else None
    if base:v=urljoin(base,v)
    return web_url(v)
def snapshot_parts(url):
    u=urlsplit(url)
    if u.hostname==ARCHIVE:
        m=REPLAY.match(u.path+('?' + u.query if u.query else ''))
        if m:return m[1],web_url(m[2])
    return None,original(url)
def scope(url):
    u=urlsplit(url); host=u.hostname.removeprefix('www.')
    parts=u.path.strip('/').split('/')
    # Shared-host sites must not crawl into unrelated accounts.
    if host in {'seesaawiki.jp','jbbs.shitaraba.net','jbbs.livedoor.jp'}:return host+'/'+ '/'.join(parts[:2])
    if host in {'wikiwiki.jp','ameblo.jp','blog.livedoor.jp','blog.goo.ne.jp'}:return host+'/'+parts[0]
    return host
def same_scope(url,seed):
    return scope(url)==scope(seed)
def permitted_resource(url,seed,kind):
    if same_scope(url,seed):return True
    # WIKIWIKI historical skins are shared across its hosted sites. Only
    # static platform assets, never another wiki page or a live host.
    u=urlsplit(url);v=urlsplit(seed)
    return (kind=='asset' and u.hostname==v.hostname=='wikiwiki.jp'
            and (u.path.startswith('/common/assets/') or u.path=='/common/user-favicon.ico')
            and Path(u.path).suffix.lower() in ASSET_SUFFIXES
            and not any(x=='..' for x in u.path.split('/')))
def site_name(url):
    s=scope(url)
    return re.sub(r'[^a-zA-Z0-9._-]+','-',s)[:90]+'-'+hashlib.sha256(s.encode()).hexdigest()[:8]
def digest(raw):return hashlib.sha256(raw).hexdigest()
def key(url):return digest(url.encode())[:24]
def decode(raw,charset=None):
    head=raw[:8192].decode('ascii','ignore')
    m=re.search(r'''charset\s*=\s*["']?\s*([a-zA-Z0-9_-]+)''',head,re.I)
    declared=m[1] if m else None
    aliases={'shift_jis':'cp932','shift-jis':'cp932','sjis':'cp932','windows-31j':'cp932','x-sjis':'cp932','euc-jp':'euc_jp'}
    encodings=['utf-8-sig',declared,charset]
    for enc in (declared,charset):
        normalized=enc.lower().replace('-','_') if enc else ''
        if normalized in ('euc_jp','eucjp'):encodings.append('euc_jis_2004')
        if normalized in ('shift_jis','sjis','cp932','windows_31j','x_sjis'):encodings.append('shift_jis_2004')
    for enc in dict.fromkeys(encodings):
        if not enc:continue
        try:return raw.decode(aliases.get(enc.lower(),enc)),enc
        except (UnicodeError,LookupError):pass
    d=UnicodeDammit(raw, is_html=True)
    if d.unicode_markup is None or d.contains_replacement_characters:
        raise UnicodeError('encoding could not be decoded losslessly; manual review required')
    return d.unicode_markup,d.original_encoding
def parse(raw,charset=None):
    text,enc=decode(raw,charset)
    return BeautifulSoup(text,'html.parser'),enc
def css_refs(text):
    for m in CSS_URL.finditer(text):yield next(x for x in m.groups() if x is not None).strip()
    for m in CSS_IMPORT.finditer(text):yield m[3]

NEWS_CODES=frozenset({'NEWS','MAINTENANCE','UPDATE','EVENT','CAMPAIGN','BACKYARD'})
def official_news_route(url):
    """Exact public news route only. Never accept account/session code values."""
    if not isinstance(url,str) or len(url)>240:
        return ''
    if re.fullmatch(r'https?://pandorasaga\.com/top/information_detail\.action\?id=[1-9][0-9]{0,9}',url):
        return 'detail'
    if not re.fullmatch(r'https?://pandorasaga\.com/top/information_past\.action(?:\?[A-Z_a-z0-9,=&]+)?',url):
        return ''
    query=urlsplit(url).query
    keys=set()
    for part in query.split('&') if query else ():
        key,sep,value=part.partition('=')
        if not sep or key in keys:return ''
        keys.add(key)
        if key=='code':
            codes=value.split(',')
            if not set(codes)<=NEWS_CODES or len(set(codes))!=len(codes):return ''
        elif key=='page':
            if not re.fullmatch(r'[1-9][0-9]{0,5}',value):return ''
        else:return ''
    return 'list'

def excluded(url):
    return not url or urlsplit(url).path.lower()=='/getloginimage' or bool(BLOCK.search(urlsplit(url).path)) or bool(re.search(r'(?:^|[&;])(?:admin|xml|google|overture|trackback|comment)(?:=|[&;]|$)',urlsplit(url).query,re.I))
def links(soup,base):
    for t in soup.find_all(True):
        if t.get('id') in ARCHIVE_IDS or t.find_parent(id=lambda x:x in ARCHIVE_IDS) or t.find_parent('form'):continue
        for attr in ('href','src','poster','background'):
            v=t.get(attr)
            if not isinstance(v,str) or v.startswith('#'):continue
            u=original(v,base)
            if excluded(u):continue
            if t.name in ('a','area') and attr=='href':yield u,'asset' if Path(urlsplit(u).path).suffix.lower() in ASSET_SUFFIXES else 'page'
            elif t.name=='link' and attr=='href' and not {x.lower() for x in (t.get('rel') or [])} & {'stylesheet','icon','shortcut','apple-touch-icon'}:continue
            elif t.name=='script' and ARCHIVE_SCRIPT.search(v):continue
            else:yield u,'asset'
        if t.has_attr('style'):
            for v in css_refs(t['style'] or ''):
                u=original(v,base)
                if not excluded(u):yield u,'asset'
        if t.name=='style':
            for v in css_refs(t.get_text()):
                u=original(v,base)
                if not excluded(u):yield u,'asset'
        if t.has_attr('srcset'):
            for part in (t['srcset'] or '').split(','):
                fields=part.split()
                if fields:
                    u=original(fields[0],base)
                    if not excluded(u):yield u,'asset'
def safe_file(root,rel):
    p=(root/rel).resolve()
    if not p.is_relative_to(root.resolve()):raise ValueError('path outside import')
    return p
def classify(raw,mime,url,kind):
    mime=mime.lower(); suffix=Path(urlsplit(url).path).suffix.lower()
    head=raw[:1024].lower()
    if mime in ('text/html','application/xhtml+xml') or re.search(br'<(?:!doctype\s+html|html|head|body)\b',head):
        return ('html','.html') if kind=='page' else ('unexpected-html',None)
    if raw.startswith(b'\x89PNG\r\n\x1a\n'):return 'image','.png'
    if raw.startswith(b'\xff\xd8\xff'):return 'image','.jpg'
    if raw.startswith((b'GIF87a',b'GIF89a')):return 'image','.gif'
    if raw.startswith(b'\x00\x00\x01\x00'):return 'image','.ico'
    if raw.startswith(b'RIFF') and raw[8:12]==b'WEBP':return 'image','.webp'
    if raw.startswith(b'wOFF'):return 'font','.woff'
    if raw.startswith(b'wOF2'):return 'font','.woff2'
    if mime=='text/css' or suffix=='.css' and mime in ('text/plain','application/octet-stream'):return 'css','.css'
    if mime in ('text/javascript','application/javascript','application/x-javascript') or suffix=='.js':return 'script','.js'
    if mime=='image/svg+xml' or suffix=='.svg':return 'svg-inert','.svg'
    if kind=='page' and mime.startswith('text/'):return 'unexpected-text',None
    return 'unsupported',None


def canonical_zip(source, output):
    """Normalize derived ZIP member order and metadata, not source captures.

    Byte stability is scoped to the same runtime/compression implementation.
    Caller supplies a temporary destination, never an original archive.
    """
    from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
    with ZipFile(source) as src, ZipFile(output,'x',ZIP_DEFLATED,compresslevel=9) as dst:
        names=src.namelist()
        if len(set(names))!=len(names):raise ValueError('Duplicate derived ZIP member')
        for name in sorted(names):
            info=ZipInfo(name,date_time=(1980,1,1,0,0,0))
            info.create_system=3
            info.external_attr=0o100600<<16
            info.compress_type=ZIP_DEFLATED
            dst.writestr(info,src.read(name),compresslevel=9)
