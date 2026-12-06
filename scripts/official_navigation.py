"""Explicit navigation substitutions between retained official HTTP/HTTPS pages.

This does not assert capture equivalence and never creates source records. Only
the scheme may differ; callers keep the actual destination's identity/date and
record the requested address as navigation provenance. Assets are not eligible.
"""
import re
from urllib.parse import urlsplit

PAGE=re.compile(r'pages/[0-9a-f]{24}\.html')

def official_address(url):
    if not isinstance(url,str):return None
    try:parsed=urlsplit(url)
    except ValueError:return None
    if (parsed.scheme not in ('http','https') or parsed.netloc!='pandorasaga.com' or
        not parsed.path.startswith('/') or parsed.fragment or '\\' in url or
        any(c in url for c in '\r\n\t')):
        return None
    return parsed

def official_scheme_counterpart(url,available):
    """Return only a missing exact URL's present opposite-scheme counterpart.

    An exact key with a None value can represent a blocked or ambiguous page;
    it still prevents substitution. The caller must validate the destination.
    """
    parsed=official_address(url)
    if not parsed or url in available:return None
    other=('https' if parsed.scheme=='http' else 'http')+url[len(parsed.scheme):]
    return other if other in available else None

def retained_scheme_navigation(url,records,source):
    """Resolve one official HTML-only fallback to a valid retained record."""
    if not official_address(source.get('actual')):return None
    selected=official_scheme_counterpart(url,records)
    if not selected:return None
    record=records[selected]
    actual=official_address(record.get('actual'))
    target=official_address(selected)
    if (record.get('status')!='downloaded' or record.get('format')!='html' or
        record.get('parseError') or not PAGE.fullmatch(record.get('clean','')) or
        record.get('requested')!=selected or not actual or
        (actual.path,actual.query)!=(target.path,target.query) or
        not re.fullmatch(r'\d{14}',record.get('timestamp',''))):
        return None
    return {'kind':'official-opposite-scheme-navigation','originalUrl':url,
            'destinationUrl':selected,'destinationActualUrl':record['actual'],
            'path':record['clean'],'capture':record['timestamp']}

def mark_navigation_fallback(tag,binding):
    """Non-text provenance only; source titles and translation nodes stay intact."""
    tag['data-archive-navigation-fallback']='opposite-scheme'
    tag['data-archive-navigation-requested']=binding['originalUrl']
    tag['data-archive-navigation-destination']=binding['destinationUrl']
    if binding.get('capture'):tag['data-archive-navigation-capture']=binding['capture']
