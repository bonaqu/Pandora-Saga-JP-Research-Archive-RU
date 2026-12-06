"""Synthetic editorial fixtures only; no private archive text or keys."""
import json
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from bs4 import BeautifulSoup

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from dom_translation import packet,apply,rebase_packet,structure
from restore_editorial import restore,sha
from build_private_review import choose,verified_packets
from export_editorial_overlays import validate
from seal_wayback import fingerprint


class AdditionalTextTest(unittest.TestCase):
    def prepared(self,root,markup='<html lang="ja"><body><p>日本語</p><b>Begin again!</b></body></html>'):
        source=root/'source.html';source.write_text(markup,encoding='utf-8')
        pack=packet(source)
        for entry in pack['entries']:entry['ru']='Японский текст'
        pack['additionalText']=[{'source':'Begin again!','ru':'Начать заново!','occurrence':0}]
        return source,pack

    def test_exact_text_preserves_markup_whitespace_and_inert_fields(self):
        with TemporaryDirectory() as td:
            root=Path(td)
            markup='''<!doctype html><html lang="ja"><head><style>Begin again!</style><script>Begin again!</script></head><body><p title="Begin again!">日本語</p><b class="slogan"> Begin again!\n</b><!--Begin again!--><div data-archive-credit="true">Begin again!</div></body></html>'''
            source,pack=self.prepared(root,markup)
            pack['additionalText'][0].update(source=' Begin again!\n',ru='Начать <заново>!')
            output=root/'translated.html';apply(source,pack,output)
            before=BeautifulSoup(markup,'html.parser');after=BeautifulSoup(output.read_text(),'html.parser')
            self.assertEqual(structure(before),structure(after))
            self.assertEqual(after.b.string,' Начать <заново>!\n')
            self.assertEqual(after.p['title'],'Begin again!')
            self.assertEqual(after.style.string,'Begin again!')
            self.assertEqual(after.script.string,'Begin again!')
            self.assertEqual(after.select_one('[data-archive-credit]').string,'Begin again!')
            self.assertIn('<!--Begin again!-->',str(after))
            self.assertEqual(source.read_text(),markup)

    def test_all_exact_occurrences_required_and_numbered_before_replacement(self):
        with TemporaryDirectory() as td:
            root=Path(td)
            source,pack=self.prepared(root,'<p>日本語</p><b>Begin again!</b><i>Begin again!</i>')
            with self.assertRaisesRegex(ValueError,'occurrence count'):apply(source,pack,root/'missing.html')
            pack['additionalText'].append({'source':'Begin again!','ru':'Ещё раз!','occurrence':1})
            apply(source,pack,root/'good.html')
            soup=BeautifulSoup((root/'good.html').read_text(),'html.parser')
            self.assertEqual(soup.b.string,'Начать заново!');self.assertEqual(soup.i.string,'Ещё раз!')
            for entries in (pack['additionalText']*2,[{**e,'occurrence':i+1} for i,e in enumerate(pack['additionalText'])]):
                with self.subTest(entries=entries),self.assertRaises(ValueError):
                    apply(source,{**pack,'additionalText':entries},root/'bad.html')
            self.assertFalse((root/'bad.html').exists())

    def test_invalid_source_schema_or_translation_rejected_without_output(self):
        with TemporaryDirectory() as td:
            root=Path(td);source,pack=self.prepared(root)
            entry=pack['additionalText'][0]
            invalid=[None,{},'text',[None],[],[{**entry,'source':'Begin'}],
                     [{**entry,'source':' Begin again!'}],[{**entry,'source':'日本語'}],
                     [{**entry,'ru':''}],[{**entry,'ru':'日本語'}],
                     [{**entry,'occurrence':True}],[{**entry,'occurrence':-1}],
                     [{**entry,'occurrence':1}],[{**entry,'occurrence':0.0}],
                     [{**entry,'attribute':'title'}]]
            # Empty additions are the defined no-op; every other malformed
            # selection fails before a file can be written.
            for additions in (x for x in invalid if x!=[]):
                with self.subTest(additions=additions),self.assertRaises(ValueError):
                    apply(source,{**pack,'additionalText':additions},root/'bad.html')
                self.assertFalse((root/'bad.html').exists())
            for markup in ('<p title="Begin again!">日本語</p>',
                           '<p>日本語</p><script>Begin again!</script>',
                           '<p>日本語</p><!--Begin again!-->',
                           '<p>日本語</p><div data-archive-credit="true">Begin again!</div>',
                           '<p>日本語</p><b>Begin <i>again!</i></b>'):
                source,pack=self.prepared(root,markup)
                with self.subTest(markup=markup),self.assertRaises(ValueError):apply(source,pack,root/'bad.html')

    def test_rebase_preserves_additions_and_rejects_source_or_count_drift(self):
        with TemporaryDirectory() as td:
            root=Path(td);source,pack=self.prepared(root)
            original=deepcopy(pack)
            source.write_text(source.read_text().replace('</body>','\n</body>'))
            rebased=rebase_packet(pack,source)
            self.assertEqual(rebased['additionalText'],pack['additionalText'])
            self.assertNotEqual(rebased['sha256'],pack['sha256'])
            self.assertEqual(pack,original)
            rebased['additionalText'][0]['ru']='Другой перевод'
            self.assertEqual(pack,original)
            markup=source.read_text()
            for changed in (markup.replace('again','once'),markup.replace('</body>','<b>Begin again!</b></body>')):
                source.write_text(changed)
                with self.assertRaisesRegex(ValueError,'Additional text'):rebase_packet(pack,source)

    def test_additional_translations_participate_in_conflict_detection(self):
        with TemporaryDirectory() as td:
            root=Path(td);source,pack=self.prepared(root)
            other=deepcopy(pack);other['additionalText'][0]['ru']='Заново'
            legacy=deepcopy(pack);del legacy['additionalText']
            for candidate in (other,legacy):
                self.assertEqual(choose([(pack,'raw','a'),(candidate,'raw','b')],source,'raw')[1],
                                 'conflicting-compatible-editions')
            chosen,status=choose([(pack,'raw','a')],source,'raw')
            self.assertEqual(status,'translated')
            self.assertEqual(chosen[0]['additionalText'],pack['additionalText'])

    def test_legacy_packets_keep_identical_serialized_output(self):
        with TemporaryDirectory() as td:
            root=Path(td);source,pack=self.prepared(root)
            del pack['additionalText']
            apply(source,pack,root/'legacy.html')
            expected='<html lang="ru"><body><p>Японский текст</p><b>Begin again!</b></body></html>'.encode()
            self.assertEqual((root/'legacy.html').read_bytes(),expected)
            self.assertNotIn('additionalText',rebase_packet(pack,source))
            apply(source,{**pack,'additionalText':[]},root/'empty.html')
            self.assertEqual((root/'empty.html').read_bytes(),expected)

    def overlay_fixture(self,root):
        source,pack=self.prepared(root);pid='a'*24
        rendered=root/'expected.html';apply(source,pack,rendered)
        raw=b'synthetic original capture';clean=source.read_bytes()
        archive=root/'123.zip'
        with ZipFile(archive,'w') as z:
            z.writestr('raw_import/example/raw/'+pid+'.bin',raw)
            z.writestr('raw_import/example/clean/pages/'+pid+'.html',clean)
        page={'version':1,'format':'ordered-ru-nodes-v1','id':pid,'sourceRun':'123',
              'cleanSha256':sha(clean),'ru':['Японский текст'],'additionalText':pack['additionalText']}
        meta={'id':pid,'sourceRun':'123','publication':'private-editorial-prepared','rawSha256':sha(raw),
              'cleanSha256':sha(clean),'translatedSha256':sha(rendered.read_bytes()),'nodes':1,'additionalTextNodes':1}
        overlay=root/'overlay.zip'
        with ZipFile(overlay,'w') as z:z.writestr(pid+'.json',json.dumps(page))
        manifest={'version':1,'format':'ordered-ru-nodes-v1','sourceRun':'123',
                  'storage':'authenticated-encrypted-editorial-packets','publicFullTranslationsAdded':0,
                  'zipSha256':sha(overlay.read_bytes()),'pages':[meta]}
        return archive,overlay,manifest,pack,rendered

    def test_overlay_roundtrip_requires_bound_additional_count_and_hash(self):
        with TemporaryDirectory() as td:
            root=Path(td);source,overlay,manifest,pack,rendered=self.overlay_fixture(root)
            path=root/'manifest.json';path.write_text(json.dumps(manifest))
            self.assertEqual(restore(source,overlay,path,root/'review'),1)
            self.assertEqual((root/'review'/('a'*24+'.html')).read_bytes(),rendered.read_bytes())
            for value in (None,0,2,True,1.0,-1):
                bad=deepcopy(manifest)
                if value is None:del bad['pages'][0]['additionalTextNodes']
                else:bad['pages'][0]['additionalTextNodes']=value
                path.write_text(json.dumps(bad))
                with self.subTest(value=value),self.assertRaisesRegex(ValueError,'Additional text node count'):
                    restore(source,overlay,path,root/'bad')
                self.assertFalse((root/'bad').exists())
            bad=deepcopy(manifest);bad['pages'][0]['translatedSha256']='f'*64
            path.write_text(json.dumps(bad))
            with self.assertRaisesRegex(ValueError,'Rendered HTML hash'):restore(source,overlay,path,root/'bad')

    def test_authenticated_recovery_carries_additions_into_selected_packet(self):
        with TemporaryDirectory() as td:
            root=Path(td);source,overlay,manifest,pack,rendered=self.overlay_fixture(root)
            cert=root/'test-cert.pem';secret=root/'test-key.pem';cipher=root/'overlay.cms'
            subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=Synthetic test',
                            '-keyout',str(secret),'-out',str(cert)],check=True,capture_output=True)
            subprocess.run(['openssl','cms','-encrypt','-binary','-aes-256-gcm','-in',str(overlay),'-outform','DER',
                            '-out',str(cipher),'-recip',str(cert),'-keyopt','rsa_padding_mode:oaep',
                            '-keyopt','rsa_oaep_md:sha256'],check=True,capture_output=True)
            pin=fingerprint(cert);ciphertext=cipher.read_bytes()
            manifest.update(recipientSha256=pin,ciphertextSha256=sha(ciphertext),ciphertextBytes=len(ciphertext))
            folder='batch-123-synthetic'
            index={'version':1,'status':'encrypted-editorial-only','bundles':[{'folder':folder,'sourceRun':'123',
                   'pages':1,'nodes':1,'ciphertextSha256':sha(ciphertext),'ciphertextBytes':len(ciphertext)}]}
            export=root/'export.zip'
            with ZipFile(export,'w') as z:
                z.writestr('index.json',json.dumps(index))
                z.writestr('editorial/'+folder+'/manifest.json',json.dumps(manifest))
                z.writestr('editorial/'+folder+'/editorial-packets.cms',ciphertext)
            stage=root/'stage';stage.mkdir()
            with patch('build_private_review.PIN',pin),patch('export_editorial_overlays.PIN',pin):
                packets,report=verified_packets(export,root,cert,secret,stage)
                self.assertEqual(packets['a'*24][0][0],pack)
                selected,status=choose(packets['a'*24],root/'source.html',manifest['pages'][0]['rawSha256'])
                self.assertEqual(status,'translated')
                apply(root/'source.html',selected[0],root/'recovered.html')
                self.assertEqual((root/'recovered.html').read_bytes(),rendered.read_bytes())
                for bad_count in (True,-1,1.0,'1'):
                    bad=deepcopy(manifest);bad['pages'][0]['additionalTextNodes']=bad_count
                    with self.subTest(count=bad_count),self.assertRaisesRegex(ValueError,'additional text node count'):
                        validate(bad,ciphertext,'123')


if __name__=='__main__':unittest.main()
