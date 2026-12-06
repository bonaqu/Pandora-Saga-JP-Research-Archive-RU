"""Recover one known official screenshot-popup link as a static image link.

No JavaScript is evaluated or retained. The source loader/clean_site verifies
all raw record hashes before publishing a clean generation; this resolver also
requires exact source and destination identities and canonical retained paths.
"""
import re

from import_common import digest, key
from official_navigation import official_address

HANDLER = re.compile(r"image\('(/img/screen_shot_img/[1-9][0-9]{0,8}\.(?:jpg|JPG))',([1-9][0-9]{0,3}),([1-9][0-9]{0,3})\)")
SHA = re.compile(r'[0-9a-f]{64}')
CAPTURE = re.compile(r'\d{14}')


def retained_gallery_link(tag, raw, source, records):
    """Return a binding only for an exact, safely retained gallery anchor."""
    if tag.name != 'a' or tag.get('href') != '#' or not isinstance(tag.get('onclick'), str):
        return None
    handler = HANDLER.fullmatch(tag['onclick'])
    if not handler:
        return None
    width, height = int(handler[2]), int(handler[3])
    if not (32 <= width <= 8192 and 32 <= height <= 8192 and width * height <= 32_000_000):
        return None
    page = official_address(source.get('actual')); requested_page = official_address(source.get('requested'))
    if (not page or not requested_page or source.get('status') != 'downloaded' or source.get('format') != 'html'
            or source.get('parseError') or digest(raw) != source.get('sha256')
            or not isinstance(source.get('timestamp'), str) or not CAPTURE.fullmatch(source['timestamp'])
            or source.get('clean') != 'pages/' + key(source['requested']) + '.html'):
        return None
    url = page.scheme + '://pandorasaga.com' + handler[1]
    if url in records:
        image = records[url]
    else:
        # A recorded response can be an alias only when one retained request
        # owns it. A missing HTTP/HTTPS counterpart is never inferred.
        matches = [record for record in records.values() if record.get('status') == 'downloaded' and record.get('actual') == url]
        if len(matches) != 1:
            return None
        image = matches[0]
    actual = official_address(image.get('actual')); requested = official_address(image.get('requested'))
    if (not actual or not requested or image.get('status') != 'downloaded' or image.get('format') != 'image'
            or image.get('parseError') or actual.path != handler[1] or requested.path != handler[1]
            or actual.query or requested.query or records.get(image['requested']) is not image
            or not isinstance(image.get('sha256'), str) or not SHA.fullmatch(image['sha256'])
            or not isinstance(image.get('timestamp'), str) or not CAPTURE.fullmatch(image['timestamp'])
            or type(image.get('bytes')) is not int or image['bytes'] <= 0
            or image.get('clean') != 'assets/' + key(image['requested']) + '.jpg'
            or image.get('raw') != 'raw/' + key(image['requested']) + '.bin'):
        return None
    return {'kind': 'official-static-gallery-link', 'originalUrl': url, 'requestedUrl': image['requested'],
            'actualUrl': image['actual'], 'path': image['clean'], 'capture': image['timestamp'],
            'sha256': image['sha256'], 'popupWidth': width, 'popupHeight': height}


def mark_gallery_link(tag, binding):
    """Add non-text provenance without changing labels or source dimensions."""
    tag['data-archive-gallery-link'] = 'static-image'
    tag['data-archive-gallery-original'] = binding['originalUrl']
    tag['data-archive-gallery-capture'] = binding['capture']
