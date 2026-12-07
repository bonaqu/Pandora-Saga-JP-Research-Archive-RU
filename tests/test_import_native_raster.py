import copy,io,json,sys,unittest
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import localized_official_images as L

class NativeRasterTests(unittest.TestCase):
    def fixture(self):
        def encoded(im):
            b=io.BytesIO();im.save(b,format='PNG');return b.getvalue()
        original=Image.new('RGBA',(6,4),(40,50,60,255));original.putpixel((0,0),(1,2,3,0))
        result=original.copy();result.putpixel((2,1),(190,210,220,255))
        files={}
        def image(name,im):
            raw=encoded(im);files[name]=raw;return dict(file=name,bytes=len(raw),sha256=L.sha(raw),width=6,height=4,format='PNG')
        source=image('originals/label.png',original);source.update(url='http://pandorasaga.com/img/label.png',capture='20101127091624')
        target=image('localized/label.png',result);prepared=image('generated/label.png',result)
        item=dict(id='label',kind=L.LOCALIZED_KIND,original=source,localized=target,allowedTextRectangles=[[1,1,5,3]],translations=[{'ja':'ニュース','ru':'Новости','rectangle':0}],reviewed=True,generation={'method':L.NATIVE_METHOD,'image':prepared,'promptStatus':'native-recipe'})
        doc={'version':1,'status':L.STATUS,'advertising':None,'images':[item]}
        self.recipe(doc,files)
        return doc,files
    def recipe(self,doc,files):
        item=doc['images'][0];g=item['generation'];r={'version':1,'method':L.NATIVE_METHOD,'originalSha256':item['original']['sha256'],'localizedSha256':item['localized']['sha256'],'rectangles':item['allowedTextRectangles'],'translations':item['translations'],'renderer':{'tool':'synthetic-test'}}
        raw=L.json_bytes(r);files['prompts/label.json']=raw;g['prompt']={'file':'prompts/label.json','sha256':L.sha(raw),'bytes':len(raw)};files['manifest.json']=L.json_bytes(doc)
    def test_native_recipe_and_metadata(self):
        d,f=self.fixture();c=L.validate_manifest(d,f);self.assertEqual(c['label']['outsideChangedPixels'],0);self.assertEqual(c['label']['changedTextPixels'],1)
        g=L.generation_metadata(d['images'][0]['generation']);L._validate_generation_metadata(g,L.NATIVE_METHOD)
        with self.assertRaises(ValueError):L._validate_generation_metadata(g,L.IMAGEGEN_METHOD)
    def test_reject_unbound_recipe_and_wrong_method(self):
        for field,value in (('method',L.IMAGEGEN_METHOD),('localizedSha256','a'*64),('originalSha256','b'*64),('rectangles',[[0,0,1,1]]),('translations',[]),('renderer',{})):
            with self.subTest(field=field):
                d,f=self.fixture();r=json.loads(f['prompts/label.json']);r[field]=value;raw=L.json_bytes(r);f['prompts/label.json']=raw;d['images'][0]['generation']['prompt'].update(bytes=len(raw),sha256=L.sha(raw))
                with self.assertRaises(ValueError):L.validate_manifest(d,f)
        d,f=self.fixture();d['images'][0]['generation']['pixelPreservation']={}
        with self.assertRaises(ValueError):L.validate_manifest(d,f)
    def test_reject_changed_alpha_and_outside_pixel_even_with_fresh_recipe(self):
        for xy,color in (((2,1),(190,210,220,180)),((0,3),(190,210,220,255))):
            with self.subTest(xy=xy):
                d,f=self.fixture();i=d['images'][0];im=Image.open(io.BytesIO(f['localized/label.png'])).convert('RGBA');im.putpixel(xy,color);b=io.BytesIO();im.save(b,format='PNG');raw=b.getvalue()
                for spec in (i['localized'],i['generation']['image']):f[spec['file']]=raw;spec.update(bytes=len(raw),sha256=L.sha(raw))
                self.recipe(d,f)
                with self.assertRaises(ValueError):L.validate_manifest(d,f)
    def test_reject_prepared_png_mismatch(self):
        d,f=self.fixture();g=d['images'][0]['generation']['image'];raw=f['originals/label.png'];f[g['file']]=raw;g.update(sha256=L.sha(raw),bytes=len(raw))
        with self.assertRaises(ValueError):L.validate_manifest(d,f)
if __name__=='__main__':unittest.main()
