import io,json,sys,unittest,zipfile,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from publish_reader_release import review_zip_metadata,verify_catalog_binding,LIMIT,UNCOMPRESSED_LIMIT

def fixture(extra=(),wrong_hash=False,duplicate_id=False,omit_page=False):
    page='raw_import/test--1234/clean/pages/'+'1'*24+'.html'
    html=b'<html lang="ru">fixture</html>'
    row=dict(path=page,title='Test',scope='example.jp/',status='translated',outputSha256='0'*64 if wrong_hash else hashlib.sha256(html).hexdigest())
    rows=[row]
    if duplicate_id:rows.append({**row,'path':page.replace('test--1234','other--4321')})
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr(page,html)
        if duplicate_id:z.writestr(rows[1]['path'],html)
        if omit_page:rows=[]
        z.writestr('review-manifest.json',json.dumps(dict(version=1,status='private-review-only',pages=rows)))
        for n,b in extra:z.writestr(n,b)
    return out.getvalue()

class ReaderReleaseTests(unittest.TestCase):
    def test_expanded_archive_has_bounded_chunks_and_rejects_excess(self):
        from seal_reader_release import CHUNK
        self.assertEqual(LIMIT,128*1024*1024)
        self.assertEqual(UNCOMPRESSED_LIMIT,256*1024*1024)
        self.assertLessEqual((LIMIT+16+CHUNK-1)//CHUNK,512)
        self.assertLessEqual(CHUNK,1024*1024)
        class Oversize:
            def __len__(self):return LIMIT+1
        with self.assertRaisesRegex(ValueError,'ZIP size limit'):review_zip_metadata(Oversize())
    def test_exact_binding(self):
        raw=fixture();m=review_zip_metadata(raw)
        self.assertEqual(m,dict(zipSha256=hashlib.sha256(raw).hexdigest(),pages=1,translated=1))
        c=dict(reviewSha256=m['zipSha256'],pages=[dict(status='translated')])
        verify_catalog_binding(m,c)
        with self.assertRaisesRegex(ValueError,'SHA-256'):verify_catalog_binding(m,{**c,'reviewSha256':'0'*64})
        with self.assertRaisesRegex(ValueError,'page count'):verify_catalog_binding(m,{**c,'pages':[dict(status='no-compatible-edition')]})
    def test_reject_invalid_archive(self):
        for raw in (fixture(wrong_hash=True),fixture(duplicate_id=True),fixture(omit_page=True),fixture(extra=[('../key.pem',b'no')]),fixture(extra=[('raw_import/test--1234/clean/pages/'+'2'*24+'.html',b'not declared')])):
            with self.assertRaises(ValueError):review_zip_metadata(raw)
