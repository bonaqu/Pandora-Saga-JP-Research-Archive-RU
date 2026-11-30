import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from assemble_wayback import file_hash
from build_private_review import verify_assembly_input
from import_common import digest,key
from prepare_local_static import prepare

PREFIX='raw_import/official/'
URL='http://pandorasaga.com/img/other.css'
STAMP='20130501131817'
CSS=b'body { color: black; }'


def record(url,raw=CSS,actual=None,replay=None,fmt='css',mime='text/css'):
    return {'status':'downloaded','requested':url,'actual':actual or url,'timestamp':STAMP,'replay':replay or 'https://web.archive.org/web/'+STAMP+'id_/'+url,'mime':mime,'format':fmt,'raw':'raw/'+key(url)+'.bin','sha256':digest(raw),'bytes':len(raw)}


def source_zip(path,rows,scope='pandorasaga.com'):
    with ZipFile(path,'w') as z:
        z.writestr(PREFIX+'manifest.json',json.dumps({'version':1,'scope':scope,'records':{u:r for u,r,b in rows}}))
        for u,r,b in rows:z.writestr(PREFIX+r['raw'],b)


class LocalStaticTests(unittest.TestCase):
    def test_prepare_exact_official_css_and_skip_redirect_duplicate_script(self):
        with TemporaryDirectory() as td:
            root=Path(td);source=root/'raw.zip';assembly=root/'assembly.zip'
            dup='http://pandorasaga.com/img/dup.css';redirect='http://pandorasaga.com/img/redir.css';wrong='http://pandorasaga.com/img/wrong.css';script='http://pandorasaga.com/js/code.js';external='http://example.jp/img/css.css'
            source_zip(source,[(URL,record(URL),CSS),(dup,record(dup),CSS),(redirect,record(redirect,actual=URL),CSS),(wrong,record(wrong,replay='https://web.archive.org/web/20000101000000id_/'+wrong),CSS),(script,record(script,fmt='script',mime='application/javascript'),CSS),(external,record(external),CSS)])
            source_zip(assembly,[(dup,record(dup),CSS)],'pandorasaga.com/')
            name='local-static-'+file_hash(source)+'.zip';out=root/name
            report=prepare(source,assembly,out)
            self.assertEqual(report['counts'],{'alreadyPresent':1,'ineligibleIdentity':2,'ineligibleCapture':1,'css':1})
            self.assertEqual(report['selected'][0]['url'],URL)
            verify_assembly_input(root,{'file':name,'sha256':file_hash(out)})
            other=root/'repeat';other.mkdir();second=other/name;prepare(source,assembly,second)
            self.assertEqual(out.read_bytes(),second.read_bytes())

    def test_integrity_mismatch_is_not_silently_discarded(self):
        with TemporaryDirectory() as td:
            root=Path(td);source=root/'raw.zip';assembly=root/'assembly.zip'
            source_zip(source,[(URL,record(URL),b'changed')]);source_zip(assembly,[],'pandorasaga.com/')
            with self.assertRaisesRegex(ValueError,'integrity mismatch'):
                prepare(source,assembly,root/('local-static-'+file_hash(source)+'.zip'))

    def test_corrupt_image_is_rejected_without_losing_valid_css(self):
        with TemporaryDirectory() as td:
            root=Path(td);source=root/'raw.zip';assembly=root/'assembly.zip';pic='http://pandorasaga.com/img/bad.png';bad=b'\x89PNG\r\n\x1a\ninvalid'
            source_zip(source,[(URL,record(URL),CSS),(pic,record(pic,bad,fmt='image',mime='image/png'),bad)]);source_zip(assembly,[],'pandorasaga.com/')
            out=root/('local-static-'+file_hash(source)+'.zip');report=prepare(source,assembly,out)
            self.assertEqual(report['counts']['css'],1)
            self.assertEqual(report['counts'].get('decodeRejected',0)+report['counts'].get('formatRejected',0),1)

    def test_reject_tampered_package_even_with_updated_outer_hash(self):
        with TemporaryDirectory() as td:
            root=Path(td);source=root/'raw.zip';assembly=root/'assembly.zip';source_zip(source,[(URL,record(URL),CSS)]);source_zip(assembly,[],'pandorasaga.com/')
            name='local-static-'+file_hash(source)+'.zip';out=root/name;prepare(source,assembly,out)
            with ZipFile(out) as z:entries={n:z.read(n) for n in z.namelist()}
            rawname=next(n for n in entries if '/raw/' in n);entries[rawname]=b'changed'
            with ZipFile(out,'w') as z:
                for n,b in entries.items():z.writestr(n,b)
            with self.assertRaisesRegex(ValueError,'capture hash mismatch'):
                verify_assembly_input(root,{'file':name,'sha256':file_hash(out)})
            with self.assertRaises(ValueError):
                verify_assembly_input(root,{'file':'../'+name,'sha256':file_hash(out)})

if __name__=='__main__':
    unittest.main()
