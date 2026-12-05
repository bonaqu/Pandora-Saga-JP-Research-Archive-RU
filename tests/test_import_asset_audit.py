import base64
import io
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from PIL import Image
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from audit_private_assets import audit,decode_image,decode_font,decode_inline_rasters
from assemble_wayback import file_hash
from build_private_review import sha

class AssetAuditTests(unittest.TestCase):
    def png(self):
        buf=io.BytesIO()
        Image.new('RGB',(3,2),'red').save(buf,format='PNG')
        return buf.getvalue()
    def test_decoders_and_format_mismatch(self):
        raw=self.png()
        self.assertEqual(decode_image(raw,'.png'),{'format':'PNG','width':3,'height':2,'framesOrIconSizes':1})
        with self.assertRaises(ValueError):decode_image(raw,'.jpg')
        with self.assertRaises(Exception):decode_image(raw[:22],'.png')
        fb=FontBuilder(1000,isTTF=True)
        fb.setupGlyphOrder(['.notdef','A'])
        fb.setupCharacterMap({65:'A'})
        glyph=TTGlyphPen(None).glyph()
        fb.setupGlyf({'.notdef':glyph,'A':glyph})
        fb.setupHorizontalMetrics({'.notdef':(500,0),'A':(500,0)})
        fb.setupHorizontalHeader(ascent=800,descent=-200)
        fb.setupNameTable({'familyName':'Fixture','styleName':'Regular'})
        fb.setupOS2(sTypoAscender=800,sTypoDescender=-200,usWinAscent=800,usWinDescent=200)
        fb.setupPost()
        fb.font.flavor='woff'
        b=io.BytesIO();fb.font.save(b)
        font=b.getvalue()
        self.assertEqual(decode_font(font,'.woff')['glyphs'],2)
        with self.assertRaises(ValueError):decode_font(font[:-1],'.woff')
    def test_inline_rasters_receive_full_decode_checks(self):
        raw=self.png();uri=b'data:image/png;base64,'+base64.b64encode(raw)
        css=b'a{background:url("'+uri+b'")} b{background:url("'+uri+b'")}'
        rows=decode_inline_rasters(css,True)
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0],{'sha256':sha(raw),'bytes':len(raw),'format':'PNG','width':3,'height':2,'framesOrIconSizes':1})
        self.assertEqual(decode_inline_rasters(b'<style>'+css+b'</style>'),rows)
        with self.assertRaises(ValueError):decode_inline_rasters(css.replace(b'image/png',b'image/svg+xml'),True)
        broken=b'data:image/png;base64,'+base64.b64encode(raw[:22])
        with self.assertRaises(Exception):decode_inline_rasters(b'a{background:url("'+broken+b'")}',True)
    def test_review_asset_inventory_and_mismatch(self):
        with TemporaryDirectory() as td:
            p=Path(td);a=p/'source.zip';r=p/'review.zip'
            prefix='raw_import/example/clean/'
            image='assets/'+'a'*24+'.png'
            css='assets/'+'b'*24+'.css'
            page='pages/'+'c'*24+'.html'
            placeholder='assets/missing.svg'
            inline=b'data:image/png;base64,'+base64.b64encode(self.png())
            files={image:self.png(),css:('a{background:url("'+Path(image).name+'")}').encode()+b'b{background:url("'+inline+b'")}',page:b'<p>test</p>',placeholder:b'<svg/>'}
            with ZipFile(a,'w') as z:
                z.writestr('raw_import/example/manifest.json','{}')
                z.writestr(prefix+'clean-manifest.json',json.dumps({'files':[{'path':n,'sha256':sha(v)} for n,v in files.items() if n!=placeholder]}))
                for n,v in files.items():z.writestr(prefix+n,v)
            def write_review(changed=None,extra=None):
                m=dict(files)
                if changed:m.update(changed)
                with ZipFile(r,'w') as z:
                    z.writestr('OPEN-PRIVATE-REVIEW.html','index')
                    z.writestr('review-manifest.json',json.dumps({'status':'private-review-only','assemblySha256':file_hash(a),'pages':[{'path':prefix+page,'outputSha256':sha(m[page])}]}))
                    for n,v in m.items():z.writestr(prefix+n,v)
                    if extra:z.writestr(extra,b'unexpected')
            write_review()
            result=audit(a,r)
            self.assertEqual((result['pages'],result['images'],result['css'],result['fonts'],result['placeholderFiles']),(1,1,1,0,1))
            self.assertEqual((result['inlineRasterReferences'],result['inlineRasterImages']),(1,1))
            write_review({image:b'changed'})
            with self.assertRaisesRegex(ValueError,'Asset changed'):audit(a,r)
            write_review(extra='raw_import/raw/private.bin')
            with self.assertRaisesRegex(ValueError,'Unexpected review ZIP entries'):audit(a,r)
if __name__=='__main__':unittest.main()
