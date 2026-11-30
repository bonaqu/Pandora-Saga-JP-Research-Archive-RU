import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import build_private_review as review
from dom_translation import packet

class ReviewedPruningTests(unittest.TestCase):
    def test_exact_projection_and_fail_closed(self):
        with TemporaryDirectory() as td:
            old=Path(td)/'old.html'; fresh=Path(td)/'fresh.html'
            def document(ids):
                return '<html><body>'+''.join('<p>日本語 '+str(i)+'</p>' for i in ids)+'</body></html>'
            old.write_text(document(range(370)),encoding='utf-8')
            keep=[i for i in range(370) if i not in review.PRUNED_IDS]
            fresh.write_text(document(keep),encoding='utf-8')
            pack=packet(old)
            for i,e in enumerate(pack['entries']):e['ru']='Русский текст '+str(i)
            raw='a'*64
            binding=(raw,review.file_hash(old),review.file_hash(fresh))
            with patch.object(review,'PRUNED_CAPTURE',binding):
                out=review.rebase_reviewed_pruning(pack,fresh,raw)
                self.assertEqual(len(out['entries']),357)
                self.assertEqual([e['ru'] for e in out['entries']],['Русский текст '+str(i) for i in keep])
                for bad in (None,'b'*64):
                    with self.assertRaises(ValueError):review.rebase_reviewed_pruning(pack,fresh,bad)
                self.assertEqual(review.choose([(pack,None,'legacy')],fresh,raw)[1],'no-compatible-edition')
                self.assertEqual(review.choose([(pack,raw,'editorial')],fresh,raw)[1],'translated')
                wrong={**pack,'entries':[dict(e) for e in pack['entries']]}
                wrong['entries'][0]['source']='改変'
                with self.assertRaises(ValueError):review.rebase_reviewed_pruning(wrong,fresh,raw)
                fresh.write_text(document(reversed(keep)),encoding='utf-8')
                with self.assertRaises(ValueError):review.rebase_reviewed_pruning(pack,fresh,raw)

if __name__=='__main__':unittest.main()
