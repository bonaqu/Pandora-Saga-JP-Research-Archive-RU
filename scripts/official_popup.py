"""Restore ten captured beginner screenshot HTML popups as ordinary links.

Only two reviewed source contexts and the ten exact retained popup captures
qualify. No JavaScript runs, no thumbnail substitutes for a missing HTML page,
and a cross-scheme link retains explicit navigation-fallback provenance.
"""
import re

from import_common import digest, key
from official_navigation import official_address, retained_scheme_navigation

SOURCES = {'http://pandorasaga.com/beginner/beginner1_1.html': ('20130507130040',
                                                      'fe858eb9534c10ef19d076426026644f88a515509f59ae69d7b1cc9f7e8903fa'),
 'https://pandorasaga.com/beginner/beginner1_1.html': ('20101127135517',
                                                       '982f41eb1749ee31d8936b791a5239405362b30eca5d24659612f4fafcbbcb49')}
TARGETS = {'http://pandorasaga.com/beginner/ss_01.html': ('20091231152616',
                                                '7bbddb27c38bb32cd7bc6a24bce7c88bcf7c5037fa4e92574e02a0b5c549d386'),
 'http://pandorasaga.com/beginner/ss_02.html': ('20091231152151',
                                                '523459dae2069ee8496dcb4dd48868426e4f786dddce055d5953b9601bf6280a'),
 'http://pandorasaga.com/beginner/ss_03.html': ('20130709121657',
                                                '4d6381fda676202ca1c036e3f8883a4ddfffe158eb8352d5d6dd370d3d0dbb43'),
 'http://pandorasaga.com/beginner/ss_04.html': ('20091231152440',
                                                '13b4a22a2bfde2ac5df712116bfb8c24df4fbc5b5c90e79530b12041edff690a'),
 'http://pandorasaga.com/beginner/ss_06.html': ('20091231152414',
                                                'eb894402000773dac0277ea07499a80e587289c6cd3209987b3ac4015035be91'),
 'http://pandorasaga.com/beginner/ss_08.html': ('20091231152431',
                                                'ee5071911682a5db8cbe0ac15342b40c9f759f5310cb0a0f2ae0fb8b9bc42792'),
 'http://pandorasaga.com/beginner/ss_09.html': ('20091231152703',
                                                'cc3d3ed5fdc58d8b7876151882f3041e8693047598ed0055fff3734be9536eb5'),
 'http://pandorasaga.com/beginner/ss_10.html': ('20091231152457',
                                                '866e064100b4d2c37604f0c10d011b333883de82752049b52e236f5f856a7015'),
 'http://pandorasaga.com/beginner/ss_11.html': ('20091231152236',
                                                '60aeba26986ac0436951e24a2141b72555554e0bfc6005000d00f9a99f0d7e27'),
 'http://pandorasaga.com/beginner/ss_12.html': ('20091231152125',
                                                '72fadd69b4cfcd1a8d64d3233613294f12b29e05126722b043e08057abe85504')}
HREF = re.compile(r"javascript:ss\('\./ss_(01|02|03|04|06|08|09|10|11|12)\.html'\);")


def retained_popup_link(tag, raw, source, records):
    if tag.name != 'a' or not isinstance(tag.get('href'), str):
        return None
    match = HREF.fullmatch(tag['href'])
    if not match:
        return None
    requested = source.get('requested')
    address = official_address(requested)
    if (not address or requested not in SOURCES or source.get('actual') != requested
            or source.get('status') != 'downloaded' or source.get('format') != 'html' or source.get('parseError')
            or (source.get('timestamp'), source.get('sha256')) != SOURCES[requested]
            or digest(raw) != source.get('sha256') or source.get('bytes') != len(raw)
            or source.get('clean') != 'pages/' + key(requested) + '.html'
            or source.get('raw') != 'raw/' + key(requested) + '.bin'):
        return None
    children = tag.find_all(True)
    if (len(children) != 1 or children[0].name != 'img' or tag.get_text(strip=True)
            or children[0].get('src') != '../img/whats/ss_' + match[1] + '.jpg'):
        return None
    original = address.scheme + '://pandorasaga.com/beginner/ss_' + match[1] + '.html'
    fallback = None
    if original in records:
        destination = original
    else:
        fallback = retained_scheme_navigation(original, records, source)
        if not fallback:
            return None
        destination = fallback['destinationUrl']
    target = records[destination]
    if (destination not in TARGETS or target.get('requested') != destination or target.get('actual') != destination
            or target.get('status') != 'downloaded' or target.get('format') != 'html' or target.get('parseError')
            or (target.get('timestamp'), target.get('sha256')) != TARGETS[destination]
            or type(target.get('bytes')) is not int or target['bytes'] <= 0
            or target.get('clean') != 'pages/' + key(destination) + '.html'
            or target.get('raw') != 'raw/' + key(destination) + '.bin'):
        return None
    binding = {'kind': 'official-static-popup-page', 'originalUrl': original, 'destinationUrl': destination,
               'destinationActualUrl': target['actual'], 'path': target['clean'],
               'capture': target['timestamp'], 'sha256': target['sha256']}
    if fallback:
        binding['navigationFallback'] = fallback
    return binding


def mark_popup_link(tag, binding):
    tag['data-archive-popup-link'] = 'static-page'
    tag['data-archive-popup-original'] = binding['originalUrl']
    tag['data-archive-popup-capture'] = binding['capture']
