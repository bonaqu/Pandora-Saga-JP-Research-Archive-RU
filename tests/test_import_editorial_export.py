import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from export_editorial_overlays import export,validate,digest,PIN,OID

class TestEncryptedExport(unittest.TestCase):
    def fixture(self,root):
        subprocess.run(['git','init','-q',str(root)],check=True)
        folder=root/'editorial/batch-123-controls';folder.mkdir(parents=True)
        cipher=b'\x30\x20'+OID+b'\0'*20
        manifest={'version':1,'sourceRun':'123','storage':'authenticated-encrypted-editorial-packets','recipientSha256':PIN,'publicFullTranslationsAdded':0,'zipSha256':'a'*64,'ciphertextBytes':len(cipher),'ciphertextSha256':digest(cipher),'pages':[{'id':'b'*24,'sourceRun':'123','publication':'private-editorial-prepared','rawSha256':'c'*64,'cleanSha256':'d'*64,'translatedSha256':'e'*64,'nodes':5}]}
        (folder/'manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
        (folder/'editorial-packets.cms').write_bytes(cipher)
        return folder,manifest,cipher
    def commit(self,root):
        subprocess.run(['git','-C',str(root),'add','.'],check=True)
        subprocess.run(['git','-C',str(root),'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','fixture'],check=True)
    def test_only_verified_pairs_exported(self):
        with TemporaryDirectory() as td:
            p=Path(td);repo=p/'repo';repo.mkdir();folder,manifest,cipher=self.fixture(repo)
            (repo/'unrelated.html').write_text('must not export')
            self.commit(repo)
            out=p/'export.zip'
            index=export(repo,'HEAD',out)
            self.assertEqual(index['bundles'][0]['pages'],1)
            self.assertEqual(index['bundles'][0]['nodes'],5)
            with ZipFile(out) as z:
                self.assertEqual(set(z.namelist()),{'index.json','editorial/batch-123-controls/manifest.json','editorial/batch-123-controls/editorial-packets.cms'})
                self.assertEqual(z.read('editorial/batch-123-controls/editorial-packets.cms'),cipher)
            with self.assertRaises(ValueError):export(repo,'HEAD',out)
    def test_reject_tamper_and_unknown_entry(self):
        with TemporaryDirectory() as td:
            p=Path(td);repo=p/'repo';repo.mkdir();folder,manifest,cipher=self.fixture(repo)
            (folder/'editorial-packets.cms').write_bytes(cipher+b'x')
            self.commit(repo)
            with self.assertRaises(ValueError):export(repo,'HEAD',p/'bad.zip')
            self.assertFalse((p/'bad.zip').exists())
            (folder/'editorial-packets.cms').write_bytes(cipher)
            (folder/'private.pem').write_text('unexpected')
            self.commit(repo)
            with self.assertRaises(ValueError):export(repo,'HEAD',p/'unknown.zip')
            self.assertFalse((p/'unknown.zip').exists())
    def test_manifest_validation(self):
        with TemporaryDirectory() as td:
            p=Path(td);folder,manifest,cipher=self.fixture(p)
            self.assertEqual(validate(manifest,cipher,'123')['nodes'],5)
            for change in ({'recipientSha256':'f'*64},{'sourceRun':'9'},{'publicFullTranslationsAdded':1},{'pages':manifest['pages']*2}):
                with self.assertRaises(ValueError):validate({**manifest,**change},cipher,'123')

    def test_hash_bound_direct_source_export(self):
        with TemporaryDirectory() as td:
            p=Path(td);repo=p/'repo';repo.mkdir()
            folder,manifest,cipher=self.fixture(repo)
            source='local-'+'f'*64
            direct=folder.with_name('batch-'+source+'-official-homepages')
            folder.rename(direct)
            manifest.update(sourceRun=source,sourceType='direct-archive-recovery',sourceSha256='f'*64)
            manifest['pages'][0]['sourceRun']=source
            (direct/'manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
            self.commit(repo)
            result=export(repo,'HEAD',p/'direct.zip')
            self.assertEqual(result['bundles'][0]['sourceRun'],source)
            with ZipFile(p/'direct.zip') as z:
                self.assertEqual(len(z.namelist()),3)
                self.assertEqual(z.read('editorial/'+direct.name+'/editorial-packets.cms'),cipher)
            for change in ({'sourceSha256':'e'*64},{'sourceType':'cloud'},{'sourceSha256':None}):
                with self.assertRaises(ValueError):validate({**manifest,**change},cipher,source)
            for invalid in ('local-'+('f'*63),'local-'+('F'*64),'../source','local-file.zip'):
                with self.assertRaises(ValueError):validate({**manifest,'sourceRun':invalid},cipher,invalid)

if __name__=='__main__':unittest.main()
