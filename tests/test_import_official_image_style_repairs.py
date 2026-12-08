import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from merge_official_image_style_repairs import merge_records

class StyleRepairTests(unittest.TestCase):
    def fixture(self):
        def desc(path,digest):return {'file':path,'sha256':digest}
        first={'id':'one','original':desc('orig/one','a'),'localized':desc('local/one','old'),
               'translations':[{'ja':'原文','ru':'Текст','rectangle':0}],
               'allowedTextRectangles':[[2,0,280,21]],
               'generation':{'image':desc('gen/old','b'),'prompt':desc('prompt/old','c')}}
        second=copy.deepcopy(first);second.update(id='two',original=desc('orig/two','d'),localized=desc('local/two','e'))
        new=copy.deepcopy(first);new['localized']=desc('local/one','new')
        new['generation']={'image':desc('gen/new','sheet'),'prompt':desc('prompt/new','brief'),
                           'pixelPreservation':{'crop':[36,24,1112,84]}}
        base={'sha256':'base','images':[first,second],'advertising':None,
              'manifest':{'images':[first,second],'advertising':None,'version':1},
              'files':{x:x.encode() for x in ('orig/one','orig/two','local/one','local/two','gen/old','prompt/old')}}
        repair={'sha256':'repair','images':[new],'advertising':None,
                'files':{'orig/one':b'orig/one','local/one':b'new','gen/new':b'sheet','prompt/new':b'brief'}}
        policy={'version':1,'status':'nine-local-repairs-byte-replayed','bundleSha256':'repair','generationSha256':'sheet',
                'images':[{'id':'one','originalSha256':'a','oldLocalizedSha256':'old','localizedSha256':'new',
                           'rectangles':[[2,0,280,21]],'generationCrop':[36,24,1112,84]}]}
        return base,repair,policy
    def test_retains_other_image_and_shared_generation(self):
        base,repair,policy=self.fixture()
        m,files,protected=merge_records(base,repair,policy)
        self.assertEqual(m['images'][1],base['images'][1])
        self.assertEqual(m['images'][0],repair['images'][0])
        self.assertTrue(all(files[n]==base['files'][n] for n in protected))
        self.assertEqual(files['local/one'],b'new')
        self.assertIn('gen/old',files)
    def test_fails_closed_for_wrong_identity_mask_text_or_hash(self):
        for kind in ('prior','translation','mask','sheet','crop','resource','ad','extra'):
            with self.subTest(kind=kind):
                b,r,p=self.fixture()
                if kind=='prior':b['images'][0]['localized']['sha256']='wrong'
                if kind=='translation':r['images'][0]['translations'][0]['ru']='Другой'
                if kind=='mask':r['images'][0]['allowedTextRectangles'][0][0]=1
                if kind=='sheet':r['images'][0]['generation']['image']['sha256']='wrong'
                if kind=='crop':r['images'][0]['generation']['pixelPreservation']['crop'][0]=40
                if kind=='resource':r['files']['gen/old']=b'unexpected'
                if kind=='ad':r['advertising']={}
                if kind=='extra':r['images'].append(copy.deepcopy(b['images'][1]))
                with self.assertRaises(ValueError):merge_records(b,r,p)

if __name__=='__main__':unittest.main()
