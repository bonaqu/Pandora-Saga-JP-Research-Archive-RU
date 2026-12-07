"""Synthetic exact-node UI attribute translations; no archive text or keys."""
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


class AdditionalAttributesTest(unittest.TestCase):
    def prepared(self,root,markup='<html lang="ja"><body><p>日本語</p><img alt="More"></body></html>'):
        source=root/'source.html';source.write_text(markup,encoding='utf-8')
        pack=packet(source)
        for entry in pack['entries']:entry['ru']='Русский текст'
        pack['additionalAttributes']=[{'tag':'img','attribute':'alt','source':'More','ru':'Подробнее','occurrence':0}]
        return source,pack

    def test_allowed_ui_fields_leave_dom_and_account_values_unchanged(self):
        with TemporaryDirectory() as td:
            root=Path(td)
            markup='''<!doctype html><html lang="ja"><body><p>日本語</p><a id="entry" href="#entry" title="More" aria-label="More">1</a><img src="image.png" alt="More"><input id="account" type="text" placeholder="More" value="More"><input type="password" value="More"><input type="submit" value="More"><option label="More">1</option></body></html>'''
            source,pack=self.prepared(root,markup)
            pack['additionalAttributes']=[{'tag':tag,'attribute':attribute,'source':'More','ru':'Ещё <текст>','occurrence':0}
                for tag,attribute in [('a','title'),('a','aria-label'),('img','alt'),('input','placeholder'),('input','value'),('option','label')]]
            output=root/'translated.html';apply(source,pack,output)
            before=BeautifulSoup(markup,'html.parser');after=BeautifulSoup(output.read_text(),'html.parser')
            self.assertEqual(structure(before),structure(after))
            for entry in pack['additionalAttributes']:
                tag=after.find(entry['tag'],{'type':'submit'}) if entry['attribute']=='value' else after.find(entry['tag'])
                self.assertEqual(tag[entry['attribute']],'Ещё <текст>')
            self.assertEqual(after.select_one('#account')['value'],'More')
            self.assertEqual(after.select_one('[type=password]')['value'],'More')
            self.assertEqual(after.a['href'],'#entry');self.assertEqual(after.img['src'],'image.png')
            self.assertEqual(source.read_text(),markup)

    def test_every_matching_tag_attribute_occurrence_is_required(self):
        with TemporaryDirectory() as td:
            root=Path(td);source,pack=self.prepared(root,'<p>日本語</p><img alt="More"><img alt="More"><a title="More">1</a>')
            with self.assertRaisesRegex(ValueError,'occurrence count'):apply(source,pack,root/'bad.html')
            pack['additionalAttributes'].append({**pack['additionalAttributes'][0],'occurrence':1,'ru':'Далее'})
            apply(source,pack,root/'good.html')
            soup=BeautifulSoup((root/'good.html').read_text(),'html.parser')
            self.assertEqual([x['alt'] for x in soup.find_all('img')],['Подробнее','Далее'])
            self.assertEqual(soup.a['title'],'More')
            with self.assertRaises(ValueError):apply(source,{**pack,'additionalAttributes':pack['additionalAttributes']*2},root/'bad.html')
            self.assertFalse((root/'bad.html').exists())

    def test_wrong_source_tag_attribute_schema_or_sensitive_value_rejected(self):
        with TemporaryDirectory() as td:
            root=Path(td);source,pack=self.prepared(root);entry=pack['additionalAttributes'][0]
            bad=[None,{},'text',[None],[{**entry,'source':'more'}],[{**entry,'source':' More'}],
                 [{**entry,'source':'日本語'}],[{**entry,'tag':'a'}],[{**entry,'tag':'IMG'}],
                 [{**entry,'attribute':'title'}],[{**entry,'attribute':'id'}],[{**entry,'attribute':'href'}],
                 [{**entry,'attribute':'src'}],[{**entry,'attribute':'onload'}],
                 [{**entry,'ru':''}],[{**entry,'ru':'日本語'}],[{**entry,'occurrence':True}],
                 [{**entry,'occurrence':1}],[{**entry,'occurrence':0.0}],[{**entry,'extra':'x'}]]
            for entries in bad:
                with self.subTest(entries=entries),self.assertRaises(ValueError):
                    apply(source,{**pack,'additionalAttributes':entries},root/'bad.html')
                self.assertFalse((root/'bad.html').exists())
            for kind in ('text','password','hidden','image','number',''):
                source,pack=self.prepared(root,f'<p>日本語</p><input type="{kind}" value="More">')
                pack['additionalAttributes']=[{**entry,'tag':'input','attribute':'value'}]
                with self.subTest(kind=kind),self.assertRaises(ValueError):apply(source,pack,root/'bad.html')
            for markup in ('<p>日本語</p><script title="More"></script>',
                           '<p>日本語</p><style title="More"></style>',
                           '<p>日本語</p><div data-archive-credit="true"><img alt="More"></div>'):
                source,pack=self.prepared(root,markup)
                if '<script' in markup:pack['additionalAttributes'][0].update(tag='script',attribute='title')
                if '<style' in markup:pack['additionalAttributes'][0].update(tag='style',attribute='title')
                with self.assertRaises(ValueError):apply(source,pack,root/'bad.html')

    def test_rebase_preserves_exact_attribute_identity_and_detects_conflicts(self):
        with TemporaryDirectory() as td:
            root=Path(td);source,pack=self.prepared(root);original=deepcopy(pack)
            source.write_text(source.read_text().replace('</body>','\n</body>'))
            rebased=rebase_packet(pack,source)
            self.assertEqual(rebased['additionalAttributes'],pack['additionalAttributes'])
            rebased['additionalAttributes'][0]['ru']='Ещё';self.assertEqual(pack,original)
            markup=source.read_text()
            for changed in (markup.replace('More','Other'),markup.replace('<img','<div'),
                            markup.replace('alt=','title='),markup.replace('</body>','<img alt="More"></body>')):
                source.write_text(changed)
                with self.assertRaisesRegex(ValueError,'Additional attribute'):rebase_packet(pack,source)
            source.write_text(markup)
            other=deepcopy(pack);other['additionalAttributes'][0]['ru']='Ещё'
            legacy=deepcopy(pack);del legacy['additionalAttributes']
            for alternative in (other,legacy):
                self.assertEqual(choose([(pack,'raw','a'),(alternative,'raw','b')],source,'raw')[1],
                                 'conflicting-compatible-editions')

    def test_legacy_serialized_bytes_stay_identical(self):
        with TemporaryDirectory() as td:
            root=Path(td);source,pack=self.prepared(root);del pack['additionalAttributes']
            expected='<html lang="ru"><body><p>Русский текст</p><img alt="More"/></body></html>'.encode()
            apply(source,pack,root/'old.html');self.assertEqual((root/'old.html').read_bytes(),expected)
            self.assertNotIn('additionalAttributes',rebase_packet(pack,source))
            apply(source,{**pack,'additionalAttributes':[]},root/'empty.html')
            self.assertEqual((root/'empty.html').read_bytes(),expected)

    def test_authenticated_overlay_roundtrip_and_manifest_count_binding(self):
        with TemporaryDirectory() as td:
            root=Path(td);source,pack=self.prepared(root);pid='a'*24
            rendered=root/'expected.html';apply(source,pack,rendered)
            self.assertIn('Подробнее',rendered.read_text())
            raw=b'synthetic raw capture';clean=source.read_bytes();archive=root/'123.zip'
            with ZipFile(archive,'w') as z:
                z.writestr('raw_import/example/raw/'+pid+'.bin',raw)
                z.writestr('raw_import/example/clean/pages/'+pid+'.html',clean)
            row={'version':1,'format':'ordered-ru-nodes-v1','id':pid,'sourceRun':'123','cleanSha256':sha(clean),
                 'ru':['Русский текст'],'additionalAttributes':pack['additionalAttributes']}
            overlay=root/'overlay.zip'
            with ZipFile(overlay,'w') as z:z.writestr(pid+'.json',json.dumps(row))
            meta={'id':pid,'sourceRun':'123','publication':'private-editorial-prepared','rawSha256':sha(raw),
                  'cleanSha256':sha(clean),'translatedSha256':sha(rendered.read_bytes()),'nodes':1,'additionalAttributeNodes':1}
            manifest={'version':1,'format':'ordered-ru-nodes-v1','sourceRun':'123','storage':'authenticated-encrypted-editorial-packets',
                      'publicFullTranslationsAdded':0,'zipSha256':sha(overlay.read_bytes()),'pages':[meta]}
            path=root/'manifest.json';path.write_text(json.dumps(manifest))
            self.assertEqual(restore(archive,overlay,path,root/'review'),1)
            self.assertEqual((root/'review'/(pid+'.html')).read_bytes(),rendered.read_bytes())
            for value in (None,0,2,True,1.0,-1):
                bad=deepcopy(manifest)
                if value is None:del bad['pages'][0]['additionalAttributeNodes']
                else:bad['pages'][0]['additionalAttributeNodes']=value
                path.write_text(json.dumps(bad))
                with self.subTest(value=value),self.assertRaisesRegex(ValueError,'Additional attribute node count'):
                    restore(archive,overlay,path,root/'bad')
                self.assertFalse((root/'bad').exists())
            cert=root/'cert.pem';key=root/'key.pem';cipher=root/'overlay.cms'
            subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=Synthetic test',
                            '-keyout',str(key),'-out',str(cert)],check=True,capture_output=True)
            subprocess.run(['openssl','cms','-encrypt','-binary','-aes-256-gcm','-in',str(overlay),'-outform','DER',
                            '-out',str(cipher),'-recip',str(cert),'-keyopt','rsa_padding_mode:oaep',
                            '-keyopt','rsa_oaep_md:sha256'],check=True,capture_output=True)
            pin=fingerprint(cert);ciphertext=cipher.read_bytes();manifest.update(recipientSha256=pin,
                ciphertextSha256=sha(ciphertext),ciphertextBytes=len(ciphertext))
            index={'version':1,'status':'encrypted-editorial-only','bundles':[{'folder':'batch-123-synthetic','sourceRun':'123',
                'pages':1,'nodes':1,'ciphertextSha256':sha(ciphertext),'ciphertextBytes':len(ciphertext)}]}
            export=root/'export.zip'
            with ZipFile(export,'w') as z:
                z.writestr('index.json',json.dumps(index));z.writestr('editorial/batch-123-synthetic/manifest.json',json.dumps(manifest))
                z.writestr('editorial/batch-123-synthetic/editorial-packets.cms',ciphertext)
            stage=root/'stage';stage.mkdir()
            with patch('build_private_review.PIN',pin),patch('export_editorial_overlays.PIN',pin):
                packets,_=verified_packets(export,root,cert,key,stage)
                self.assertEqual(packets[pid][0][0],pack)
                for value in (True,-1,1.0,'1'):
                    bad=deepcopy(manifest);bad['pages'][0]['additionalAttributeNodes']=value
                    with self.assertRaisesRegex(ValueError,'additional attribute node count'):validate(bad,ciphertext,'123')


if __name__=='__main__':unittest.main()
