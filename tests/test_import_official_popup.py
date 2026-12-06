import json
import sys
import unittest
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import official_popup as popup
import build_private_review as review
from assemble_wayback import assemble
from clean_wayback_html import clean_html, clean_site
from dom_translation import nodes
from import_common import digest, key

SOURCE = 'http://pandorasaga.com/beginner/beginner1_1.html'
DEST = 'http://pandorasaga.com/beginner/ss_01.html'
HREF = "javascript:ss('./ss_01.html');"


def record(url, data, capture='20130507130040'):
    return dict(status='downloaded', format='html', requested=url, actual=url,
                timestamp=capture, sha256=digest(data), bytes=len(data), charset='utf-8', mime='text/html',
                raw='raw/' + key(url) + '.bin', clean='pages/' + key(url) + '.html')


def fixture(href=HREF, source_url=SOURCE, thumbnail='../img/whats/ss_01.jpg'):
    raw=('<!doctype html><html><head><title>概要</title></head><body><p>内容</p>'
         '<a href="'+href+'"><img src="'+thumbnail+'" alt="説明" width="100"></a></body></html>').encode()
    target=b'<html><body><a href="javascript:window.close()"><img src="../img/whats/ss_01b.jpg" width="800" height="579"></a></body></html>'
    source=record(source_url,raw);destination=record(DEST,target,'20091231152616')
    return raw,source,target,destination


class OfficialPopupTests(unittest.TestCase):
    def pins(self, source, destination):
        return patch.multiple(popup, SOURCES={source['requested']:(source['timestamp'],source['sha256'])},
                              TARGETS={DEST:(destination['timestamp'],destination['sha256'])})

    def test_literal_popup_becomes_retained_html_with_original_text_and_thumbnail(self):
        raw,source,target,destination=fixture();bindings=[]
        with self.pins(source,destination):
            cleaned,_=clean_html(raw,source,{SOURCE:source,DEST:destination},set(),popup_bindings=bindings)
        soup=BeautifulSoup(cleaned,'html.parser')
        self.assertEqual(soup.a['href'],key(DEST)+'.html')
        self.assertEqual(soup.a['data-archive-popup-link'],'static-page')
        self.assertEqual(soup.img['width'],'100')
        self.assertEqual([(k,a,v) for k,t,a,v in nodes(soup)],[(k,a,v) for k,t,a,v in nodes(BeautifulSoup(raw,'html.parser'))])
        self.assertEqual(len(bindings),1)
        self.assertEqual((bindings[0]['destinationUrl'],bindings[0]['capture'],bindings[0]['sha256']), (DEST,destination['timestamp'],destination['sha256']))
        self.assertNotIn('ss_01b.jpg',soup.a['href'],'retained HTML is the target, never a thumbnail replacement')
        cleaned_target,_=clean_html(target,destination,{DEST:destination},set())
        self.assertFalse(BeautifulSoup(cleaned_target,'html.parser').a.has_attr('href'),'close-window JS stays inert')

    def test_missing_https_target_gets_only_an_explicit_retained_http_navigation_fallback(self):
        url=SOURCE.replace('http:','https:');raw,source,_,destination=fixture(source_url=url)
        nav=[];bindings=[]
        with self.pins(source,destination):
            cleaned,_=clean_html(raw,source,{url:source,DEST:destination},set(),navigation_bindings=nav,popup_bindings=bindings)
        a=BeautifulSoup(cleaned,'html.parser').a
        self.assertEqual(a['href'],key(DEST)+'.html');self.assertEqual(len(nav),1)
        self.assertEqual(a['data-archive-navigation-requested'],DEST.replace('http:','https:'))
        self.assertEqual(a['data-archive-navigation-destination'],DEST)
        self.assertEqual(a['data-archive-navigation-capture'],'20091231152616')
        blocked={**destination,'requested':DEST.replace('http:','https:'),'status':'failed'}
        with self.pins(source,destination):
            cleaned,_=clean_html(raw,source,{url:source,DEST:destination,blocked['requested']:blocked},set())
        self.assertFalse(BeautifulSoup(cleaned,'html.parser').a.has_attr('href'))

    def test_other_javascript_paths_numbers_and_thumbnail_mismatches_stay_inert(self):
        for href in ["javascript:ss('./ss_05.html');", "javascript:ss('./ss_01.html');alert(1)",
                     "javascript:ss('../ss_01.html');", "javascript:ss('//other.invalid/a');", "javascript:ss('data:text/html,x');",
                     "javascript:ss('./ss_01.html?x=1');", "javascript:SS('./ss_01.html');", "javascript:window.ss('./ss_01.html');"]:
            raw,source,_,destination=fixture(href=href)
            with self.pins(source,destination):cleaned,_=clean_html(raw,source,{SOURCE:source,DEST:destination},set())
            self.assertFalse(BeautifulSoup(cleaned,'html.parser').a.has_attr('href'),href)
        raw,source,_,destination=fixture(thumbnail='../img/whats/ss_02.jpg')
        with self.pins(source,destination):cleaned,_=clean_html(raw,source,{SOURCE:source,DEST:destination},set())
        self.assertFalse(BeautifulSoup(cleaned,'html.parser').a.has_attr('href'))

    def test_unreviewed_or_changed_source_and_unverified_target_do_not_activate(self):
        raw,source,_,destination=fixture()
        for changes in [{'sha256':'0'*64},{'timestamp':'20140101000000'},{'actual':'https://other.invalid/a'},
                        {'requested':'https://other.invalid/a'},{'clean':'pages/../../outside.html'},{'bytes':0},{'status':'failed'}]:
            bad={**source,**changes}
            with self.pins(source,destination):cleaned,_=clean_html(raw,bad,{SOURCE:bad,DEST:destination},set())
            self.assertFalse(BeautifulSoup(cleaned,'html.parser').a.has_attr('href'),changes)
        for changes in [{'sha256':'0'*64},{'timestamp':'20140101000000'},{'actual':'https://other.invalid/a'},
                        {'clean':'pages/../../outside.html'},{'raw':'../outside.bin'},{'status':'failed'},{'format':'image'},{'bytes':0}]:
            bad={**destination,**changes}
            with self.pins(source,destination):cleaned,_=clean_html(raw,source,{SOURCE:source,DEST:bad},set())
            self.assertFalse(BeautifulSoup(cleaned,'html.parser').a.has_attr('href'),changes)
        with self.pins(source,destination):cleaned,_=clean_html(raw+b'changed',source,{SOURCE:source,DEST:destination},set())
        self.assertFalse(BeautifulSoup(cleaned,'html.parser').a.has_attr('href'))
        with self.pins(source,destination):cleaned,_=clean_html(raw,source,{SOURCE:source},set())
        self.assertFalse(BeautifulSoup(cleaned,'html.parser').a.has_attr('href'))

    def test_clean_generation_keeps_source_bytes_and_counts_popup_bindings(self):
        raw,source,target,destination=fixture()
        with TemporaryDirectory() as td:
            folder=Path(td);(folder/'raw').mkdir()
            for r,b in [(source,raw),(destination,target)]:(folder/r['raw']).write_bytes(b)
            manifest=json.dumps({'scope':'pandorasaga.com/','records':{SOURCE:source,DEST:destination}}).encode()
            (folder/'manifest.json').write_bytes(manifest)
            with self.pins(source,destination):clean=clean_site(folder)
            result=json.loads((clean/'clean-manifest.json').read_text())
            row=next(r for r in result['files'] if r['url']==SOURCE)
            self.assertEqual(len(row['staticPopupLinks']),1)
            self.assertEqual((folder/'manifest.json').read_bytes(),manifest)
            self.assertEqual((folder/source['raw']).read_bytes(),raw)
            self.assertEqual((folder/destination['raw']).read_bytes(),target)
            (folder/destination['raw']).write_bytes(target+b'changed')
            with self.pins(source,destination),self.assertRaisesRegex(ValueError,'raw hash mismatch'):clean_site(folder)

    def test_assembly_and_review_count_popup_links_as_existing_html_destinations(self):
        raw,source,target,destination=fixture()
        with TemporaryDirectory() as td:
            directory=Path(td);archive=directory/'source.zip';assembly=directory/'assembly.zip';review_zip=directory/'review.zip'
            with ZipFile(archive,'w') as z:
                prefix='raw_import/source/'
                z.writestr(prefix+'manifest.json',json.dumps({'version':1,'scope':'pandorasaga.com/','records':{SOURCE:source,DEST:destination}}))
                z.writestr(prefix+source['raw'],raw);z.writestr(prefix+destination['raw'],target)
            with self.pins(source,destination):report=assemble([archive],assembly)
            self.assertEqual(len(report['staticPopupReferences']),1)
            self.assertEqual(report['staticPopupReferences'][0]['destinationUrl'],DEST)
            with patch.object(review,'verified_packets',return_value=(defaultdict(list),[])),patch.object(review,'verify_assembly_input'):
                result=review.build(assembly,directory,None,None,None,review_zip)
            self.assertEqual(result['navigation']['staticPopupPageLinks'],1)
            self.assertEqual(result['navigation']['localHtmlLinks'],1)
            self.assertEqual(result['navigation']['missingLocalHtmlTargets'],0)
            self.assertEqual(sum(len(r.get('staticPopupLinks',[])) for r in result['pages']),1)

if __name__=='__main__':unittest.main()
