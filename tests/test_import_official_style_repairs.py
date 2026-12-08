import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from merge_official_image_style_repairs import merge_records

class StyleRepairTests(unittest.TestCase):
    def fixture(self):
        def item(ident, old=True):
            return {'id':ident,'original':{'file':'originals/'+ident+'.jpg','sha256':'a'*64},
                    'localized':{'file':'localized/'+ident+'.png','sha256':('b' if old else 'c')*64},
                    'generation':{'image':{'file':'generated/'+ident+'.png','sha256':('d' if old else 'e')*64},
                                  'pixelPreservation':{'crop':[1,2,3,4]}},
                    'allowedTextRectangles':[[0,0,10,10]],'translations':[{'ja':'ニュース','ru':'Новости','rectangle':0}],
                    'reviewed':True,'kind':'localized-image'}
        a,other,b=item('gold'),item('keep'),item('gold',False)
        bf={'originals/gold.jpg':b'original','localized/gold.png':b'old','generated/gold.png':b'old-gen',
            'originals/keep.jpg':b'keep-orig','localized/keep.png':b'keep-local','generated/keep.png':b'keep-gen'}
        rf={'originals/gold.jpg':b'original','localized/gold.png':b'new','generated/gold.png':b'new-gen'}
        base={'manifest':{'images':[a,other],'advertising':None},'images':[a,other],'advertising':None,'files':bf}
        repair={'manifest':{'images':[b],'advertising':None},'images':[b],'advertising':None,'files':rf,'sha256':'f'*64}
        policy={'version':1,'status':'nine-local-repairs-byte-replayed','bundleSha256':'f'*64,'generationSha256':'e'*64,
                'images':[{'id':'gold','originalSha256':'a'*64,'oldLocalizedSha256':'b'*64,'localizedSha256':'c'*64,
                           'rectangles':[[0,0,10,10]],'generationCrop':[1,2,3,4]}]}
        return base,repair,policy

    def test_exact_repair_preserves_unrelated_image(self):
        base,repair,policy=self.fixture(); before=copy.deepcopy(base)
        manifest,files,protected=merge_records(base,repair,policy)
        self.assertEqual(manifest['images'][0],repair['images'][0]);self.assertEqual(manifest['images'][1],base['images'][1])
        self.assertEqual(files['localized/gold.png'],b'new');self.assertEqual(files['localized/keep.png'],b'keep-local')
        self.assertEqual(protected,{'originals/keep.jpg','localized/keep.png','generated/keep.png'})
        self.assertEqual(base,before)

    def test_reject_stale_hash_wrong_mask_or_changed_text(self):
        for kind in ('old-hash','new-hash','bundle','mask','text','crop','original','unplanned'):
            with self.subTest(kind=kind):
                b,r,p=self.fixture();item=r['images'][0]
                if kind=='old-hash':b['images'][0]['localized']['sha256']='1'*64
                if kind=='new-hash':item['localized']['sha256']='1'*64
                if kind=='bundle':r['sha256']='1'*64
                if kind=='mask':item['allowedTextRectangles']=[[1,1,10,10]]
                if kind=='text':item['translations'][0]['ru']='Другое'
                if kind=='crop':item['generation']['pixelPreservation']['crop']=[0,0,3,4]
                if kind=='original':item['original']['sha256']='1'*64
                if kind=='unplanned':r['images'].append(copy.deepcopy(b['images'][1]))
                with self.assertRaises(ValueError):merge_records(b,r,p)

    def test_shared_file_collision_rejected(self):
        b,r,p=self.fixture();r['files']['localized/keep.png']=b'changed'
        with self.assertRaisesRegex(ValueError,'another image'):merge_records(b,r,p)

if __name__=='__main__':unittest.main()
