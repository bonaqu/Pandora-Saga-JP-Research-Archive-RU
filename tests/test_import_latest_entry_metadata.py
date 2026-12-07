import ast
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
parsed=ast.parse((ROOT/'scripts/check.py').read_text())
node=next(x for x in parsed.body if isinstance(x,ast.FunctionDef) and x.name=='check_latest_official_entry')
namespace={}
exec(compile(ast.Module(body=[node],type_ignores=[]),'check.py','exec'),namespace)
check=namespace['check_latest_official_entry']


class LatestEntryMetadataTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.output=Path(self.tmp.name)
        self.catalog={'pages':[
            {'id':'1'*24,'scope':'pandorasaga.com/','status':'translated','limited':False,'capture':'20101127142237','placeholders':0,'officialRoute':'https://pandorasaga.com/index.action'},
            {'id':'2'*24,'scope':'pandorasaga.com/','status':'translated','limited':False,'capture':'20200220004206','placeholders':51,'officialRoute':'http://pandorasaga.com/index.action'},
        ]}
        for name in ('private-review.html','private-review.js','reader-cloud.js','nav.js','style.css'):
            (self.output/name).write_text('Synthetic public shell: '+name)
        (self.output/'index.html').write_text('<a href="private-review.html#site='+('2'*24)+'">Official entry</a>')
        (self.output/'archive-catalog.json').write_text(json.dumps(self.catalog))
        def digest(name):return hashlib.sha256((self.output/name).read_bytes()).hexdigest()
        entry={'version':1,'status':'verified-latest-usable-official-home-entry','entryDocumentSha256':digest('index.html'),
               'catalogSha256':digest('archive-catalog.json'),'usableHomeCandidatesChecked':2,'selectedCapture':'20200220004206',
               'cardClickPassed':True,'configuredEntryPassed':True,'unlockedLatestPassed':True,'readerHomeButtonPassed':True}
        names=('private-review.html','private-review.js','reader-cloud.js','nav.js','style.css','archive-catalog.json')
        self.assembly={'derivedHeader2020':{'version':1},'encryptedReaderAudit':{'defaultOfficialEntry':entry,
                        'catalogSha256':digest('archive-catalog.json'),'shellFiles':{name:digest(name) for name in names}}}

    def test_exact_late_entry_and_shell_pass(self):
        check(self.assembly,self.catalog,self.output)

    def test_late_header_requires_real_entry_proof(self):
        del self.assembly['encryptedReaderAudit']['defaultOfficialEntry']
        with self.assertRaises((KeyError,AssertionError)):check(self.assembly,self.catalog,self.output)

    def test_old_capture_cannot_replace_the_latest_observed_home(self):
        self.assembly['encryptedReaderAudit']['defaultOfficialEntry']['selectedCapture']='20101127142237'
        with self.assertRaises(AssertionError):check(self.assembly,self.catalog,self.output)

    def test_changed_actual_index_or_shell_is_rejected(self):
        for name in ('index.html','private-review.html','reader-cloud.js','archive-catalog.json'):
            with self.subTest(name=name):
                original=(self.output/name).read_bytes()
                (self.output/name).write_bytes(original+b'changed')
                with self.assertRaises(AssertionError):check(self.assembly,self.catalog,self.output)
                (self.output/name).write_bytes(original)

    def test_all_actual_entry_observations_are_required_true(self):
        for field in ('cardClickPassed','configuredEntryPassed','unlockedLatestPassed','readerHomeButtonPassed'):
            for value in (False,1):
                with self.subTest(field=field,value=value):
                    changed=copy.deepcopy(self.assembly)
                    changed['encryptedReaderAudit']['defaultOfficialEntry'][field]=value
                    with self.assertRaises(AssertionError):check(changed,self.catalog,self.output)

    def test_candidate_count_is_exact_integer(self):
        for value in (1,3,True,2.0):
            with self.subTest(value=value):
                changed=copy.deepcopy(self.assembly)
                changed['encryptedReaderAudit']['defaultOfficialEntry']['usableHomeCandidatesChecked']=value
                with self.assertRaises(AssertionError):check(changed,self.catalog,self.output)

    def test_current_catalog_cannot_claim_an_older_default(self):
        catalog=copy.deepcopy(self.catalog)
        catalog['pages'][0]['capture']='20200301000000'
        with self.assertRaises(AssertionError):check(self.assembly,catalog,self.output)

    def test_earlier_release_without_late_header_keeps_its_schema(self):
        check({},self.catalog,self.output)


if __name__=='__main__':unittest.main()
