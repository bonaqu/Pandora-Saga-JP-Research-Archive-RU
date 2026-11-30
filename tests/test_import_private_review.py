import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from build_private_review import build,choose,sha
from dom_translation import packet
from assemble_wayback import file_hash

class ReviewTests(unittest.TestCase):
    def test_conflicts_and_capture_binding(self):
        with TemporaryDirectory() as td:
            p=Path(td)/'source.html';p.write_text('<p>日本語</p>',encoding='utf-8')
            a=packet(p);a['entries'][0]['ru']='Текст'
            b=packet(p);b['entries'][0]['ru']='Другой текст'
            self.assertEqual(choose([(a,'wrong','cloud')],p,'right')[1],'no-compatible-edition')
            self.assertEqual(choose([(a,None,'legacy'),(b,'right','cloud')],p,'right')[0][0]['entries'][0]['ru'],'Другой текст')
            self.assertEqual(choose([(a,'right','a'),(b,'right','b')],p,'right')[1],'conflicting-compatible-editions')
    def test_review_preserves_original_navigation_and_assets(self):
        with TemporaryDirectory() as td:
            root=Path(td);source=root/'123.zip';source.write_bytes(b'original package')
            a='a'*24;b='b'*24;image='c'*24
            prefix='raw_import/example/clean/'
            data={f'pages/{a}.html':f'<html><body><p>日本語</p><a href="{b}.html">次</a><img src="../assets/{image}.gif"></body></html>'.encode(),
                  f'pages/{b}.html':b'<html><body>Unedited</body></html>',
                  f'assets/{image}.gif':b'GIF89aTEST'}
            rows=[{'url':'https://example.jp/'+p,'path':p,'sha256':sha(v)} for p,v in data.items()]
            m={'records':{r['url']:{'clean':r['path'],'sha256':'raw-'+r['path']} for r in rows}}
            zpath=root/'assembly.zip'
            with ZipFile(zpath,'w') as z:
                z.writestr('raw_import/assembly-report.json',json.dumps({'inputs':[{'file':'123.zip','sha256':file_hash(source)}],'cleanedHtml':2}))
                z.writestr('raw_import/example/manifest.json',json.dumps(m))
                z.writestr(prefix+'clean-manifest.json',json.dumps({'files':rows}))
                z.writestr(prefix+'assets/missing.svg',b'<svg/>')
                z.writestr('raw_import/example/raw/secret.bin',b'not for review')
                for p,v in data.items():z.writestr(prefix+p,v)
            src=root/'page.html';src.write_bytes(data[f'pages/{a}.html'])
            pack=packet(src)
            for e in pack['entries']:e['ru']='Перевод'
            args=(zpath,root,root/'export.zip',root/'cert.pem',root/'key.pem')
            out=root/'review.zip'
            from collections import defaultdict
            packets=defaultdict(list,{a:[(pack,'raw-pages/'+a+'.html','cloud')]})
            with patch('build_private_review.verified_packets',return_value=(packets,[])):
                report=build(*args,out)
                self.assertEqual([x['status'] for x in report['pages']],['translated','no-compatible-edition'])
                with ZipFile(out) as z:
                    self.assertIn('Перевод',z.read(prefix+f'pages/{a}.html').decode())
                    self.assertIn('href="'+b+'.html"',z.read(prefix+f'pages/{a}.html').decode())
                    self.assertEqual(z.read(prefix+f'pages/{b}.html'),data[f'pages/{b}.html'])
                    self.assertEqual(z.read(prefix+f'assets/{image}.gif'),data[f'assets/{image}.gif'])
                    self.assertIn('OPEN-PRIVATE-REVIEW.html',z.namelist())
                    self.assertFalse(any('/raw/' in n for n in z.namelist()))
                with self.assertRaises(ValueError):build(*args,out)
                source.write_bytes(b'changed source')
                with self.assertRaises(ValueError):build(*args,root/'bad.zip')
                self.assertFalse((root/'bad.zip').exists())
if __name__=='__main__':unittest.main()
