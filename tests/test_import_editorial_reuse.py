import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from suggest_editorial_reuse import identity, candidate_index, suggest


def entry(i, source, ru=None, kind='text', attribute=None, flag=False):
    row=dict(id=i,kind=kind,attribute=attribute,source=source,ru=ru)
    if flag:row['retainJapanese']=True
    return row


def packet(*entries):
    return {'version':1,'sha256':'a'*64,'entries':list(entries)}


class EditorialReuseTests(unittest.TestCase):
    def test_exact_identity_preserves_inner_content_and_attribute_kind(self):
        a=entry(0,' 前へ ')
        self.assertEqual(identity(a),identity(entry(1,'前へ')))
        for b in (entry(2,'前 へ'),entry(2,'前へ。'),entry(2,'前へ',kind='attr',attribute='title')):
            self.assertNotEqual(identity(a),identity(b))

    def test_agreement_deduplicates_provenance_and_does_not_apply(self):
        p=packet(entry(0,'前へ','Назад'),entry(1,'前へ','Назад'))
        index=candidate_index({'one':[(p,'raw-a','a')],'two':[(p,'raw-b','b')]})
        r=suggest(packet(entry(0,' 前へ ')),index)
        self.assertEqual(r['counts'],{'nodes':1,'unanimous':1,'conflicting':0,'unmatched':0})
        row=r['entries'][0]
        self.assertIsNone(row['ru']);self.assertEqual(row['source'],' 前へ ')
        self.assertEqual(row['candidate']['ru'],'Назад')
        self.assertEqual(row['candidate']['sources'],[{'id':'one','bundle':'a'},{'id':'two','bundle':'b'}])

    def test_conflicts_and_unbound_legacy_never_auto_choose(self):
        idx=candidate_index({'one':[(packet(entry(0,'戻る','Назад')),'hash','a'),(packet(entry(0,'戻る','Вернуться')),'hash','b'),(packet(entry(0,'次へ','Далее')),None,'legacy')]})
        r=suggest(packet(entry(0,'戻る'),entry(1,'次へ')),idx)
        self.assertEqual(r['counts'],{'nodes':2,'unanimous':0,'conflicting':1,'unmatched':1})
        self.assertNotIn('candidate',r['entries'][0]);self.assertEqual(len(r['entries'][0]['candidateVariants']),2)
        self.assertTrue(all(x['ru'] is None for x in r['entries']))

    def test_flag_is_part_of_variant_identity(self):
        p=packet(entry(0,'記号','Символ ・',flag=True))
        idx=candidate_index({'one':[(p,'hash','a')]})
        r=suggest(packet(entry(0,'記号')),idx)
        self.assertTrue(r['entries'][0]['candidate']['retainJapanese'])
        with self.assertRaises(ValueError):
            candidate_index({'one':[(packet(entry(0,'記号','Символ ・')),'hash','a')]})

    def test_empty_or_unreviewed_authenticated_entries_fail(self):
        for ru in (None,'','  ','日本語'):
            with self.assertRaises(ValueError):
                candidate_index({'one':[(packet(entry(0,'記号',ru)),'hash','a')]})

if __name__=='__main__':
    unittest.main()
