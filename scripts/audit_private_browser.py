"""Read-only browser audit of a private review ZIP in a trusted environment.

No network fetching, publication or historical script execution. A blocked
browser reports the restriction; it does not change policy or retry elsewhere.
"""
import argparse
import hashlib
import json
import mimetypes
import re
from collections import Counter
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
from zipfile import ZipFile
from assemble_wayback import file_hash, member, MAX_RECORD, MAX_TOTAL

HOST = '127.0.0.1:18765'
ORIGIN = 'http://' + HOST
PAGE = re.compile(r'raw_import/[A-Za-z0-9._-]+/clean/pages/[0-9a-f]{24}\.html')
ASSET = re.compile(r'raw_import/[A-Za-z0-9._-]+/clean/assets/(?:missing\.svg|[0-9a-f]{24}\.(?:jpg|jpeg|png|gif|webp|ico|css|woff|woff2))')
CSP = "default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; base-uri 'none'; form-action 'none'; connect-src 'none'; script-src 'none'; object-src 'none'; frame-src 'none'"
TYPES = {'.woff':'font/woff','.woff2':'font/woff2','.ico':'image/x-icon','.svg':'image/svg+xml','.html':'text/html; charset=utf-8','.css':'text/css; charset=utf-8'}


def inventory(z):
    names = z.namelist()
    if len(set(names)) != len(names):
        raise ValueError('Duplicate ZIP member')
    if sum(z.getinfo(n).file_size for n in names) > MAX_TOTAL:
        raise ValueError('ZIP exceeds review budget')
    report = json.loads(member(z, 'review-manifest.json', MAX_RECORD))
    if report.get('status') != 'private-review-only' or report.get('version') != 1:
        raise ValueError('Not a private review')
    pages = [r['path'] for r in report['pages']]
    if not pages or len(set(pages)) != len(pages) or any(not PAGE.fullmatch(p) for p in pages):
        raise ValueError('Invalid review page inventory')
    found = {n for n in names if PAGE.fullmatch(n)}
    assets = {n for n in names if ASSET.fullmatch(n)}
    if found != set(pages) or set(names) != found | assets | {'review-manifest.json', 'OPEN-PRIVATE-REVIEW.html'}:
        raise ValueError('Unexpected review ZIP member or page inventory')
    for r in report['pages']:
        if hashlib.sha256(member(z, r['path'], MAX_RECORD)).hexdigest() != r.get('outputSha256'):
            raise ValueError('Review page hash mismatch')
    return pages, assets


def route_target(url, allowed):
    u = urlsplit(url)
    if u.scheme != 'http' or u.netloc != HOST:
        return None, 'external'
    # Only the canonical encoded member path is allowed. No query or traversal.
    name = unquote(u.path[1:]) if u.path.startswith('/') else ''
    if u.query or name not in allowed or u.path != '/' + quote(name):
        return None, 'missing'
    return name, None


INSPECT = '''() => {
 const images=Array.from(document.images);
 const source=i=>Boolean(i.getAttribute('src') || i.getAttribute('srcset'));
 const placeholder=i=>i.getAttribute('data-archive-missing')==='true' || (i.getAttribute('src')||'').endsWith('/missing.svg');
 const loaded=i=>i.complete && i.naturalWidth>0;
 const styles=Array.from(document.querySelectorAll('link[rel~="stylesheet"][href]'));
 return {images:images.length,imagesWithoutSource:images.filter(i=>!source(i)).length,
 placeholderImages:images.filter(placeholder).length,loadedImages:images.filter(i=>source(i)&&loaded(i)).length,
 failedImages:images.filter(i=>source(i)&&i.complete&&!loaded(i)).length,deferredImages:images.filter(i=>source(i)&&!i.complete).length,
 stylesheetLinks:styles.length,loadedStylesheets:styles.filter(i=>i.sheet!==null).length,
 viewportWidth:innerWidth,scrollWidth:document.documentElement.scrollWidth,bodyPresent:Boolean(document.body),scriptElements:document.scripts.length,activeForms:document.forms.length};
}'''


def summarize(review_sha, pages, assets, rows, status, chromium=None, reason=None):
    result = {'version':1, 'status':status, 'reviewSha256':review_sha,
              'expectedPages':len(pages), 'inventoryAssetFiles':len(assets),
              'renderedPages':len(rows), 'chromium':chromium,
              'viewport':{'width':1440,'height':900}, 'pages':rows}
    if reason:
        result['reason'] = reason
    if status == 'offline-browser-render-only':
        if len(rows) != len(pages):
            raise ValueError('Incomplete rendering cannot be marked successful')
        keys = ('images','imagesWithoutSource','placeholderImages','loadedImages','failedImages','deferredImages','stylesheetLinks','loadedStylesheets','scriptElements','activeForms')
        totals = {k:sum(r[k] for r in rows) for k in keys}
        totals.update(pages=len(rows), pagesWithBody=sum(r['bodyPresent'] for r in rows),
                      pagesWithHorizontalOverflow=sum(r['scrollWidth']>r['viewportWidth'] for r in rows),
                      externalRequests=sum(r['requests'].get('external',0) for r in rows),
                      missingLocalRequests=sum(r['requests'].get('missing',0) for r in rows),
                      servedRequests=sum(r['requests'].get('served',0) for r in rows))
        result['totals'] = totals
    return result


def preflight(review):
    with ZipFile(review) as z:
        pages, assets = inventory(z)
    return summarize(file_hash(review), pages, assets, [], 'offline-browser-preflight-only')


def audit(review, chromium):
    from playwright.sync_api import sync_playwright, Error
    rows = []
    with ZipFile(review) as z, sync_playwright() as pw:
        pages, assets = inventory(z)
        allowed = set(pages) | assets
        version = None
        browser = None
        try:
            browser = pw.chromium.launch(executable_path=str(chromium), headless=True,
                args=['--disable-background-networking','--disable-component-update','--no-default-browser-check'])
            version = browser.version
            context = browser.new_context(java_script_enabled=False, service_workers='block',
                viewport={'width':1440,'height':900}, accept_downloads=False)
            requests = Counter()
            def serve(route):
                target, error = route_target(route.request.url, allowed)
                if error or route.request.method != 'GET':
                    requests[error or 'method'] += 1
                    route.abort()
                    return
                requests['served'] += 1
                suffix = Path(target).suffix
                route.fulfill(status=200, content_type=TYPES.get(suffix, mimetypes.guess_type(target)[0] or 'application/octet-stream'),
                    headers={'Content-Security-Policy':CSP,'X-Content-Type-Options':'nosniff'}, body=member(z,target,MAX_RECORD))
            context.route('**/*', serve)
            page = context.new_page()
            for path in pages:
                requests.clear()
                response = page.goto(ORIGIN+'/'+quote(path), wait_until='load', timeout=15000)
                if not response or response.status != 200:
                    return summarize(file_hash(review),pages,assets,rows,'offline-browser-incomplete',version,'navigation-failed')
                page.evaluate('() => document.fonts.ready')
                data = page.evaluate(INSPECT)
                rows.append(dict(path=path, **data, requests=dict(requests)))
            return summarize(file_hash(review),pages,assets,rows,'offline-browser-render-only',version)
        except Error as exc:
            # Never include raw page URLs, policy details or browser logs in reports.
            if 'ERR_BLOCKED_BY_ADMINISTRATOR' in str(exc):
                return summarize(file_hash(review),pages,assets,rows,'offline-browser-blocked',version,'ERR_BLOCKED_BY_ADMINISTRATOR')
            return summarize(file_hash(review),pages,assets,rows,'offline-browser-incomplete',version,'browser-error')
        finally:
            if browser is not None:
                browser.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--review',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--chromium',type=Path)
    p.add_argument('--preflight-only',action='store_true')
    a = p.parse_args()
    if a.preflight_only == bool(a.chromium):
        p.error('Choose exactly one: --preflight-only or --chromium')
    if a.output.exists():
        p.error('Use a new report output')
    d = preflight(a.review) if a.preflight_only else audit(a.review,a.chromium)
    with a.output.open('x',encoding='utf-8') as f:
        json.dump(d,f,ensure_ascii=False,indent=2); f.write('\n')
    print(json.dumps({k:v for k,v in d.items() if k!='pages'},ensure_ascii=False))
    return 0 if d['status'] in ('offline-browser-preflight-only','offline-browser-render-only') else 2


if __name__ == '__main__':
    raise SystemExit(main())
