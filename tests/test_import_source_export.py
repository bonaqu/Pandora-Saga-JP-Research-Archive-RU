import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from export_source_packages import export,restore,digest,OID,PIN,ALGORITHM

class SourceRecoveryTests(unittest.TestCase):
    def make_repo(self,root):
        repo=root/'repo';repo.mkdir()
        def git(*args):return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.DEVNULL)
        git('init','-q');git('config','user.name','Test');git('config','user.email','test@example.invalid')
        def commit():git('add','.');git('commit','-qm','fixture')
        for run in ('123','456'):
            folder=repo/'imports'/('run-'+run);folder.mkdir(parents=True)
            data=b'\x30'+OID+run.encode()+b'x'*22
            name='package.cms.part0000';(folder/name).write_bytes(data)
            m={'version':1,'runId':run,'algorithm':ALGORITHM,'recipientSha256':PIN,'ciphertextSha256':digest(data),'ciphertextBytes':len(data),'zipSha256':'a'*64,'parts':[{'file':name,'bytes':len(data),'sha256':digest(data)}]}
            (folder/'manifest.json').write_text(json.dumps(m))
        (repo/'state.json').write_text('not an export member')
        (repo/'private-key-fixture.txt').write_text('must not export')
        commit()
        return repo,commit
    def test_exact_export_and_local_restore(self):
        with TemporaryDirectory() as td:
            root=Path(td);repo,_=self.make_repo(root);out=root/'out.zip'
            index=export(repo,'HEAD',out,expected=['123','456'])
            self.assertEqual([x['runId'] for x in index['bundles']],['123','456'])
            with ZipFile(out) as z:
                self.assertEqual(set(z.namelist()),{'index.json','imports/run-123/manifest.json','imports/run-123/package.cms.part0000','imports/run-456/manifest.json','imports/run-456/package.cms.part0000'})
                self.assertEqual(json.loads(z.read('index.json')),index)
            subset=export(repo,'HEAD',root/'subset.zip',runs=['456'])
            self.assertEqual([x['runId'] for x in subset['bundles']],['456'])
            with self.assertRaises(ValueError):export(repo,'HEAD',out)
            with self.assertRaises(ValueError):export(repo,'HEAD',root/'bad.zip',expected=['missing'])
            self.assertFalse((root/'bad.zip').exists())
            def fake_unseal(folder,cert,key,dest):
                self.assertTrue((folder/'manifest.json').is_file())
                dest.write_bytes(b'validated fixture')
            with patch('export_source_packages.fingerprint',return_value=PIN),patch('export_source_packages.unseal',side_effect=fake_unseal):
                dest=root/'restored';self.assertEqual(restore(out,root/'cert',root/'key',dest),index)
                self.assertEqual(sorted(p.name for p in dest.iterdir()),['123.zip','456.zip'])
                with self.assertRaises(ValueError):restore(out,root/'cert',root/'key',dest)
                outer=root/'artifact.zip'
                with ZipFile(outer,'w') as z:z.write(out,'source-recovery.zip')
                wrapped=root/'wrapped'
                self.assertEqual(restore(outer,root/'cert',root/'key',wrapped),index)
                self.assertEqual(sorted(p.name for p in wrapped.iterdir()),['123.zip','456.zip'])

    def test_reject_bad_part_and_extra_tree_entry(self):
        with TemporaryDirectory() as td:
            root=Path(td);repo,commit=self.make_repo(root)
            p=repo/'imports/run-123/package.cms.part0000'
            old=p.read_bytes();p.write_bytes(old+b'bad');commit()
            with self.assertRaises(ValueError):export(repo,'HEAD',root/'bad.zip')
            self.assertFalse((root/'bad.zip').exists())
            p.write_bytes(old);(p.parent/'unexpected.html').write_text('forbidden');commit()
            with self.assertRaises(ValueError):export(repo,'HEAD',root/'bad.zip')
            self.assertFalse((root/'bad.zip').exists())
    def test_restore_rejects_mismatched_index_and_unexpected_member(self):
        with TemporaryDirectory() as td:
            root=Path(td);repo,_=self.make_repo(root)
            original=root/'original.zip';export(repo,'HEAD',original)
            with ZipFile(original) as z:members={n:z.read(n) for n in z.namelist()}
            i=json.loads(members['index.json']);i['bundles'][0]['zipSha256']='b'*64
            members['index.json']=json.dumps(i).encode()
            bad=root/'bad.zip'
            with ZipFile(bad,'w') as z:
                for n,b in members.items():z.writestr(n,b)
            with patch('export_source_packages.fingerprint',return_value=PIN),patch('export_source_packages.unseal') as unseal:
                with self.assertRaises(ValueError):restore(bad,root/'cert',root/'key',root/'output')
                unseal.assert_not_called()
                self.assertFalse((root/'output').exists())
                with ZipFile(bad,'a') as z:z.writestr('../outside','no')
                with self.assertRaises(ValueError):restore(bad,root/'cert',root/'key',root/'output')
                self.assertFalse((root/'output').exists())
if __name__=='__main__':unittest.main()
