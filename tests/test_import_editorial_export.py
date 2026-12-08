import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from export_editorial_overlays import export,merge_exports,validate,digest,PIN,OID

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


    def test_union_of_fixed_git_trees_and_repeatable_export(self):
        with TemporaryDirectory() as td:
            p=Path(td);repo=p/'repo';repo.mkdir()
            folder,manifest,cipher=self.fixture(repo);self.commit(repo)
            first=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD']).decode().strip()
            second=folder.with_name('batch-123-other');second.mkdir()
            (second/'manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
            (second/'editorial-packets.cms').write_bytes(cipher)
            self.commit(repo)
            a=p/'a.zip';b=p/'b.zip'
            index=export(repo,first,a,['HEAD'])
            self.assertEqual(len(index['bundles']),2)
            self.assertEqual(index['checkpointCommit'],first)
            self.assertEqual(len(index['additionalCommits']),1)
            export(repo,first,b,['HEAD'])
            self.assertEqual(a.read_bytes(),b.read_bytes())
            # Removing half a pair must fail even if another ref has it.
            (folder/'manifest.json').unlink();self.commit(repo)
            with self.assertRaisesRegex(ValueError,'Incomplete'):
                export(repo,first,p/'half.zip',['HEAD'])
            self.assertFalse((p/'half.zip').exists())

    def test_conflicting_folder_across_refs_fails_closed(self):
        with TemporaryDirectory() as td:
            p=Path(td);repo=p/'repo';repo.mkdir()
            folder,manifest,cipher=self.fixture(repo);self.commit(repo)
            first=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD']).decode().strip()
            manifest['pages'][0]['translatedSha256']='f'*64
            (folder/'manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
            self.commit(repo)
            with self.assertRaisesRegex(ValueError,'Conflicting'):
                export(repo,first,p/'conflict.zip',['HEAD'])
            self.assertFalse((p/'conflict.zip').exists())

    def test_offline_export_union_checks_index_and_inventory(self):
        with TemporaryDirectory() as td:
            p=Path(td);repo=p/'repo';repo.mkdir()
            folder,manifest,cipher=self.fixture(repo);self.commit(repo)
            a=p/'first.zip';export(repo,'HEAD',a)
            second=folder.with_name('batch-123-other');folder.rename(second);self.commit(repo)
            b=p/'second.zip';export(repo,'HEAD',b)
            out=p/'union.zip'
            index=merge_exports([a,b,a],out)
            self.assertEqual(len(index['bundles']),2)
            self.assertEqual(len(index['inputExportSha256']),3)
            with ZipFile(out) as z:
                self.assertEqual(len(z.namelist()),5)
                for name in z.namelist():
                    if name.endswith('.cms'):self.assertEqual(z.read(name),cipher)
            for variant in ('wrong-index','extra','duplicate-folder','wrong-hash'):
                bad=p/(variant+'.zip')
                with ZipFile(a) as z,ZipFile(bad,'w') as dst:
                    for name in z.namelist():
                        raw=z.read(name)
                        if name=='index.json':
                            doc=json.loads(raw)
                            if variant=='wrong-index':doc['bundles'][0]['pages']+=1
                            if variant=='duplicate-folder':doc['bundles']*=2
                            if variant=='wrong-hash':doc['bundles'][0]['ciphertextSha256']='0'*64
                            raw=json.dumps(doc).encode()
                        dst.writestr(name,raw)
                    if variant=='extra':dst.writestr('unrelated.txt','not part of export')
                with self.subTest(variant=variant),self.assertRaises(ValueError):
                    merge_exports([a,bad],p/('out-'+variant+'.zip'))
                self.assertFalse((p/('out-'+variant+'.zip')).exists())

    def test_offline_union_refuses_conflicting_verified_manifest(self):
        with TemporaryDirectory() as td:
            p=Path(td);repo=p/'repo';repo.mkdir()
            folder,manifest,cipher=self.fixture(repo);self.commit(repo)
            a=p/'first.zip';export(repo,'HEAD',a)
            manifest['pages'][0]['translatedSha256']='f'*64
            (folder/'manifest.json').write_text(json.dumps(manifest),encoding='utf-8');self.commit(repo)
            b=p/'second.zip';export(repo,'HEAD',b)
            with self.assertRaisesRegex(ValueError,'Conflicting'):
                merge_exports([a,b],p/'conflict.zip')
            self.assertFalse((p/'conflict.zip').exists())

if __name__=='__main__':unittest.main()
