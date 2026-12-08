import copy
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from compose_official_image_bundles import append_supplement, prepare, write_verified


class ComposeOfficialImagesTests(unittest.TestCase):
    def fixture(self):
        manifest={'images':[{'id':'one','original':{'sha256':'a'*64}}],'advertising':None}
        files={'manifest.json':b'base','originals/one.jpg':b'one'}
        supplement={'images':[{'id':'two','original':{'sha256':'b'*64}}],
            'advertising':None,'files':{'manifest.json':b'new','originals/two.jpg':b'two'}}
        return manifest,files,supplement

    def test_append_preserves_old_records_and_files(self):
        m,f,s=self.fixture()
        before=copy.deepcopy((m,f,s))
        result,data=append_supplement(m,f,s)
        self.assertEqual(result['images'],m['images']+s['images'])
        self.assertEqual(data,{**f,'originals/two.jpg':b'two'})
        self.assertEqual((m,f,s),before)
        result['images'][0]['id']='different'
        self.assertEqual(m['images'][0]['id'],'one')

    def test_reject_overlaps_and_ad(self):
        for kind in ('id','hash','file','advertising'):
            with self.subTest(kind=kind):
                m,f,s=self.fixture()
                if kind=='id':s['images'][0]['id']='one'
                if kind=='hash':s['images'][0]['original']['sha256']='a'*64
                if kind=='file':s['files']['originals/one.jpg']=b'one'
                if kind=='advertising':s['advertising']={}
                with self.assertRaises(ValueError):append_supplement(m,f,s)

    def test_no_implicit_partial(self):
        for kwargs in ({},{'gold':{},'partial':True},{'gold':{}},{'policy':{},'partial':True}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                prepare({}, {}, None, **kwargs)

    def test_canonical_writer_and_hash(self):
        with tempfile.TemporaryDirectory() as d:
            data={'z':b'last','a':b'first'}
            a=Path(d)/'a.zip';b=Path(d)/'b.zip'
            digest=write_verified(data,a)
            self.assertEqual(write_verified(dict(reversed(list(data.items()))),b,digest),digest)
            self.assertEqual(a.read_bytes(),b.read_bytes())
            with ZipFile(a) as z:
                self.assertEqual(z.namelist(),['a','z'])
                self.assertTrue(all(z.read(n)==v for n,v in data.items()))
            with self.assertRaises(FileExistsError):write_verified(data,a)
            with self.assertRaises(ValueError):write_verified(data,Path(d)/'c.zip','0'*64)

if __name__=='__main__':unittest.main()
