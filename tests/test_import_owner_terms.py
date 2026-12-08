import copy
import csv
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from bs4 import BeautifulSoup
from dom_translation import packet, apply, structure
import reviewed_editorial_corrections as c
from build_private_review import choose

class OwnerTermsTests(unittest.TestCase):
    def setUp(self):
        self.pid='a'*24
        self.raw='b'*64
        self.label='editorial/test'
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.src=Path(self.temp.name)/'source.html'
        self.src.write_text('<html><body><p>マゴットとブロウフライ</p><p>ビットヴァイパー</p><p>キャリオンクローラー</p><p>マゴットとシャグラット</p><p>メガロマゴット</p><a href="#target">その他</a><p id="target">レックスナチュラリス</p></body></html>',encoding='utf-8')
        self.old=packet(self.src)
        for e,value in zip(self.old['entries'],['Сразись с опарышами и мясными мухами.','Тарантулы и бит-вайперы (ビットヴァイパー)','Победи каррион-кроулеров (キャリオンクローラー).','Опасайся: опарыши и шаграты (シャグラット).','Мегаломаггот','Прочее','Лекс натуралис']):
            e['ru']=value
            if '（' in value or any(t in value for t in ('ビットヴァイパー','キャリオンクローラー','シャグラット')):e['retainJapanese']=True
        self.edits={0:('slug_obl','fly_obl'),1:('snake_gloss',),2:('giant_slug',),3:('slug_pl',),6:('nature_title',)}

    def binding(self,old=None,edits=None,label=None):
        return {self.pid:{'raw':self.raw,'packet':c.canonical_packet_sha256(self.old if old is None else old),'label':self.label if label is None else label,'edits':self.edits if edits is None else edits}}

    def test_exact_pins_choose_and_dom_application(self):
        original=copy.deepcopy(self.old)
        for label in ('editorial/test','legacy'):
            with self.subTest(label=label),patch.dict(c.OWNER_TERM_PINS,self.binding(label=label),clear=True):
                bound=None if label=='legacy' else self.raw
                match,status=choose([(self.old,bound,label)],self.src,self.raw,page_id=self.pid)
                self.assertEqual(status,'translated')
                fixed=match[0]
                self.assertEqual(fixed['entries'][0]['ru'],'Сразись со слизнями и зелёными мухами.')
                self.assertEqual(fixed['entries'][1]['ru'],'Тарантулы и голубые змеи')
                self.assertEqual(fixed['entries'][2]['ru'],'Победи гигантских слизней.')
                self.assertFalse(fixed['entries'][1].get('retainJapanese'))
                self.assertFalse(fixed['entries'][2].get('retainJapanese'))
                self.assertTrue(fixed['entries'][3]['retainJapanese'])
                self.assertEqual(fixed['entries'][4],self.old['entries'][4])
                self.assertEqual(fixed['entries'][6]['ru'],'Природное восстановление')
                out=Path(self.temp.name)/'ru.html';apply(self.src,fixed,out)
                doc=BeautifulSoup(out.read_text(encoding='utf-8'),'html.parser')
                self.assertEqual(structure(BeautifulSoup(self.src.read_text(encoding='utf-8'),'html.parser')),structure(doc))
                self.assertEqual(doc.a['href'],'#target')
                self.assertEqual(doc.find(id='target').get_text(),'Природное восстановление')
        self.assertEqual(self.old,original)

    def test_unrelated_capture_or_edition_unchanged(self):
        with patch.dict(c.OWNER_TERM_PINS,self.binding(),clear=True):
            for pid,raw,label in [('c'*24,self.raw,self.label),(self.pid,'d'*64,self.label),(self.pid,self.raw,'other')]:
                self.assertIs(c.correct_reviewed_owner_terms(self.old,page_id=pid,raw_sha256=raw,label=label),self.old)

    def test_packet_tampering_fails_closed(self):
        altered=copy.deepcopy(self.old);altered['entries'][5]['ru']='Другой текст'
        with patch.dict(c.OWNER_TERM_PINS,self.binding(),clear=True),self.assertRaisesRegex(ValueError,'packet identity changed'):
            c.correct_reviewed_owner_terms(altered,page_id=self.pid,raw_sha256=self.raw,label=self.label)

    def test_exact_source_and_single_span_guards(self):
        for kind in ('wrong-source','duplicate-span','wrong-kind'):
            with self.subTest(kind=kind):
                old=copy.deepcopy(self.old)
                if kind=='wrong-source':old['entries'][0]['source']='別'
                elif kind=='duplicate-span':old['entries'][0]['ru']+=' с опарышами'
                else:old['entries'][0]['kind']='attr'
                with patch.dict(c.OWNER_TERM_PINS,self.binding(old=old),clear=True),self.assertRaises(ValueError):
                    c.correct_reviewed_owner_terms(old,page_id=self.pid,raw_sha256=self.raw,label=self.label)

    def test_contextual_spelling_and_inflection_remain_source_bound(self):
        old=copy.deepcopy(self.old)
        old['entries'][1].update(source='ビットヴァイパー',ru='Тарантулы и ямкоголовые змеи')
        old['entries'][2].update(source='ピットヴァイパー',ru='Но удар ямкоголовой змеи очень силён!')
        pins=self.binding(old=old,edits={1:('snake_legacy',),2:('snake_legacy_genitive',)})
        before=copy.deepcopy(old)
        with patch.dict(c.OWNER_TERM_PINS,pins,clear=True):
            result=c.correct_reviewed_owner_terms(old,page_id=self.pid,raw_sha256=self.raw,label=self.label)
            self.assertEqual(result['entries'][1]['ru'],'Тарантулы и голубые змеи')
            self.assertEqual(result['entries'][2]['ru'],'Но удар голубой змеи очень силён!')
            self.assertEqual(old,before)
            self.assertIs(c.correct_reviewed_owner_terms(old,page_id=self.pid,raw_sha256='0'*64,label=self.label),old)

    def test_owner_glossary_and_reviewed_pins(self):
        terms={}
        for name in ('glossary.csv','glossary-extra.csv'):
            with (ROOT/'data'/name).open(encoding='utf-8-sig',newline='') as f:terms.update({r['jp']:r['ru'] for r in csv.DictReader(f)})
        for jp,ru in c.OWNER_GAME_TERMS.items():
            self.assertEqual(terms[jp].casefold(),ru.casefold(),jp)
        self.assertEqual(len(c.OWNER_TERM_PINS),12)
        self.assertEqual(sum(len(x['edits']) for x in c.OWNER_TERM_PINS.values()),41)
        pin=c.OWNER_TERM_PINS['1367565b727d41a64e47f457']
        self.assertEqual(pin['edits'][44],('snake_legacy',))
        self.assertEqual(pin['edits'][45],('snake_legacy_genitive',))
        self.assertNotIn('ピットヴァイパー',c.OWNER_GAME_TERMS)
        for x in c.OWNER_TERM_PINS.values():
            self.assertRegex(x['raw'],r'^[a-f0-9]{64}$')
            self.assertRegex(x['packet'],r'^[a-f0-9]{64}$')
            self.assertTrue(all(k in c.OWNER_TERM_EDITS for edits in x['edits'].values() for k in edits))

if __name__=='__main__':unittest.main()
