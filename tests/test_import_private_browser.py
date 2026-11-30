import hashlib
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from audit_private_browser import inventory, preflight, route_target, summarize, ORIGIN

PAGE='raw_import/example.jp--test/clean/pages/'+'a'*24+'.html'
ASSET='raw_import/example.jp--test/clean/assets/'+'b'*24+'.css'
BODY=b'<!doctype html><html><body>Fixture</body></html>'


def fixture(path, body=BODY, extra=None, status='private-review-only', duplicate=False):
    report={'version':1,'status':status,'pages':[{'path':PAGE,'outputSha256':hashlib.sha256(BODY).hexdigest()}]}
    with ZipFile(path,'w') as z:
        z.writestr('review-manifest.json',json.dumps(report))
        z.writestr('OPEN-PRIVATE-REVIEW.html','Fixture')
        z.writestr(PAGE,body)
        z.writestr(ASSET,'body { color: black; }')
        if duplicate:
            z.writestr(PAGE,BODY)
        if extra:
            z.writestr(extra,b'unexpected')


class PrivateBrowserTests(unittest.TestCase):
    def test_preflight_validates_inventory_and_never_claims_rendering(self):
        with TemporaryDirectory() as td:
            path=Path(td)/'review.zip';fixture(path)
            result=preflight(path)
            self.assertEqual(result['status'],'offline-browser-preflight-only')
            self.assertEqual(result['reviewSha256'],hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual((result['expectedPages'],result['inventoryAssetFiles'],result['renderedPages']),(1,1,0))
            self.assertNotIn('totals',result)

    def test_reject_modified_page_and_unexpected_archive_content(self):
        with TemporaryDirectory() as td:
            for i,opts in enumerate(({'body':b'altered'},{'extra':'raw_import/example.jp--test/raw/secret.bin'},{'status':'public'},{'extra':'../evil.html'})):
                path=Path(td)/f'{i}.zip';fixture(path,**opts)
                with self.assertRaises(ValueError):
                    preflight(path)

    def test_canonical_route_and_external_rejection(self):
        allow={PAGE,ASSET}
        self.assertEqual(route_target(ORIGIN+'/'+PAGE,allow),(PAGE,None))
        for url in (ORIGIN+'/'+PAGE+'?q=1',ORIGIN+'//'+PAGE,ORIGIN+'/'+PAGE.replace('raw_import','%72aw_import'),ORIGIN+'/../'+PAGE,ORIGIN+'/missing'):
            self.assertEqual(route_target(url,allow),(None,'missing'))
        for url in ('https://'+ORIGIN.split('//')[1]+'/'+PAGE,'http://example.jp/'+PAGE,'http://user@'+ORIGIN.split('//')[1]+'/'+PAGE,'file:///'+PAGE):
            self.assertEqual(route_target(url,allow),(None,'external'))

    def test_partial_or_blocked_run_never_claims_full_success(self):
        result=summarize('a'*64,[PAGE],{ASSET},[],'offline-browser-blocked','fixture','ERR_BLOCKED_BY_ADMINISTRATOR')
        self.assertEqual(result['renderedPages'],0)
        self.assertEqual(result['reason'],'ERR_BLOCKED_BY_ADMINISTRATOR')
        self.assertNotIn('totals',result)
        with self.assertRaises(ValueError):
            summarize('a'*64,[PAGE],{ASSET},[],'offline-browser-render-only','fixture')

    def test_complete_run_aggregates_observations(self):
        row=dict(images=2,imagesWithoutSource=0,placeholderImages=1,loadedImages=2,failedImages=0,deferredImages=0,stylesheetLinks=1,loadedStylesheets=1,scriptElements=0,activeForms=0,bodyPresent=True,scrollWidth=1500,viewportWidth=1440,requests={'served':4})
        result=summarize('a'*64,[PAGE],{ASSET},[row],'offline-browser-render-only','fixture')
        self.assertEqual(result['renderedPages'],1)
        self.assertEqual(result['totals']['pagesWithHorizontalOverflow'],1)
        self.assertEqual(result['totals']['placeholderImages'],1)
        self.assertEqual(result['totals']['servedRequests'],4)

if __name__=='__main__':
    unittest.main()
