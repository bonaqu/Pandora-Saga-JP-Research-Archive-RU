import copy
import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from official_image_terms import (REMAKE_PINS, REMAKE_LABELS, STATUS_SOURCE,
                                  ADEPT_SOURCE, PINNED_REGIONS, validate_image_terms)

ROOT=Path(__file__).resolve().parents[1]

def fixture(source):
    rows=PINNED_REGIONS[source]
    return {'original':{'sha256':source},'allowedTextRectangles':[list(b) for _,_,b in rows],
            'translations':[dict({'ja':jp} if jp not in ('P','EXP') else
                                 {'source':jp,'sourceLanguage':'en'},ru=ru,rectangle=i)
                            for i,(jp,ru,_) in enumerate(rows)]}

class OfficialImageTermsTests(unittest.TestCase):
    def test_exact_remake_crosswalk(self):
        doc=json.loads((ROOT/'data/terminology-crosswalk.json').read_text(encoding='utf-8'))
        rows={r['id']:r for r in doc['rows']}
        for jp,(ident,canonical,*forms) in REMAKE_LABELS.items():
            self.assertEqual((rows[ident]['jp'],rows[ident]['ru']),(jp,canonical))
        for path,sha in REMAKE_PINS.items():
            self.assertTrue(any(x.get('repo')=='bonaqu/Pandora-Saga-Simulator-remaked' and
                                x.get('path')==path and x.get('blob')==sha for x in doc['sources']))
    def test_known_screenshot_and_heading(self):
        for source in (STATUS_SOURCE,ADEPT_SOURCE):
            self.assertTrue(validate_image_terms(fixture(source))['pinnedImage'])
    def test_reject_incorrect_labels(self):
        for i,ru in ((9,'Живучесть'),(11,'Ловкость'),(12,'Сноровка'),(12,'ЛФК'),
                     (19,'Холод'),(22,'Тьма'),(15,'Меткость')):
            with self.subTest(i=i,ru=ru):
                obj=fixture(STATUS_SOURCE);obj['translations'][i]['ru']=ru
                with self.assertRaises(ValueError):validate_image_terms(obj)
        for ru in ('Путь аколита','Путь священника'):
            obj=fixture(ADEPT_SOURCE);obj['translations'][0]['ru']=ru
            with self.assertRaises(ValueError):validate_image_terms(obj)
    def test_reject_mask_and_source_identity_changes(self):
        for kind in ('mask','source','omit'):
            obj=fixture(STATUS_SOURCE)
            if kind=='mask':obj['allowedTextRectangles'][9][2]+=20
            if kind=='source':obj['translations'][9]['ja']='能力値'
            if kind=='omit':obj['translations'].pop()
            with self.subTest(kind=kind),self.assertRaises(ValueError):validate_image_terms(obj)
    def test_damage_and_unknown_prose(self):
        item={'original':{'sha256':'0'*64},'translations':[{'ja':'マゴット 28のダメージ！','ru':'Слизень: 28 урона!','rectangle':0}]}
        self.assertEqual(validate_image_terms(item)['knownLabels'],1)
        item['translations'][0]['ru']='Слизень: 280% урона!'
        with self.assertRaises(ValueError):validate_image_terms(item)
        item['translations'][0].update(ja='冷たい風',ru='Холодный ветер')
        self.assertEqual(validate_image_terms(item)['knownLabels'],0)
if __name__=='__main__':unittest.main()
