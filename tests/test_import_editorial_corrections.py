import copy
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import build_private_review as review
import reviewed_editorial_corrections as corrections
from dom_translation import packet

DEFAULT_PACKET = object()


class ReviewedEditorialCorrectionsTests(unittest.TestCase):
    def setUp(self):
        self.page_id = 'a' * 24
        self.raw = 'b' * 64
        self.old = {
            'version': 1, 'sha256': 'c' * 64,
            'extra': {'retained': ['unchanged']},
            'entries': [
                {'id': i, 'kind': 'text', 'attribute': None,
                 'source': 'サポート', 'ru': 'кролля'}
                for i in range(3)
            ],
        }

    def binding(self, old=DEFAULT_PACKET, ids=(0, 2)):
        return {self.page_id: {
            'rawSha256': self.raw,
            'packetSha256': corrections.canonical_packet_sha256(self.old if old is DEFAULT_PACKET else old),
            'entryIds': ids,
        }}

    def correct(self, old=DEFAULT_PACKET, **changes):
        args = dict(page_id=self.page_id, raw_sha256=self.raw, label='legacy')
        args.update(changes)
        return corrections.correct_reviewed_legacy_packet(self.old if old is DEFAULT_PACKET else old, **args)

    def test_exact_binding_changes_only_reviewed_ru_fields_in_independent_copy(self):
        retained = copy.deepcopy(self.old)
        expected = copy.deepcopy(self.old)
        for i in (0, 2):
            expected['entries'][i]['ru'] = 'Поддержка'
        with patch.object(corrections, 'REVIEWED_SUPPORT_LABELS', self.binding()):
            result = self.correct()
            self.assertEqual(result, expected)
            self.assertEqual(self.old, retained)
            self.assertIsNot(result, self.old)
            # The identical unreviewed word at entry 1 remains unchanged.
            self.assertEqual(result['entries'][1]['ru'], 'кролля')
            result['extra']['retained'].append('copy only')
            self.assertEqual(self.old, retained)
            # Applying again cannot widen the authorized correction.
            self.assertIs(self.correct(expected), expected)

    def test_other_page_capture_or_edition_is_untouched(self):
        with patch.object(corrections, 'REVIEWED_SUPPORT_LABELS', self.binding()):
            for args in ({'page_id': None}, {'page_id': 'd' * 24},
                         {'raw_sha256': None}, {'raw_sha256': 'd' * 64},
                         {'label': 'editorial/batch-123'}, {'label': None}):
                with self.subTest(args=args):
                    self.assertIs(self.correct(**args), self.old)

    def test_entire_packet_hash_binds_all_translations_and_metadata(self):
        changes = [
            lambda p: p.update(sha256='d' * 64),
            lambda p: p.update(extra={'retained': ['changed']}),
            lambda p: p['entries'][1].update(ru='Другая редакция'),
            lambda p: p['entries'][1].update(retainJapanese=True),
            lambda p: p['entries'].reverse(),
        ]
        with patch.object(corrections, 'REVIEWED_SUPPORT_LABELS', self.binding()):
            for change in changes:
                bad = copy.deepcopy(self.old)
                change(bad)
                self.assertIs(self.correct(bad), bad)

    def test_source_translation_and_entry_identity_must_match_even_with_hash_binding(self):
        changes = [
            {'source': '別の原文'}, {'ru': 'Другая редакция'}, {'id': 1},
            {'id': False}, {'kind': 'attr'}, {'attribute': 'title'},
        ]
        for change in changes:
            bad = copy.deepcopy(self.old)
            bad['entries'][0].update(change)
            with self.subTest(change=change), patch.object(
                    corrections, 'REVIEWED_SUPPORT_LABELS', self.binding(bad)):
                self.assertIs(self.correct(bad), bad)
        bad = copy.deepcopy(self.old)
        bad['entries'].pop()
        with patch.object(corrections, 'REVIEWED_SUPPORT_LABELS', self.binding(bad)):
            self.assertIs(self.correct(bad), bad)

    def test_canonical_hash_ignores_json_key_order_but_not_field_values(self):
        reordered = dict(reversed(list(self.old.items())))
        self.assertEqual(corrections.canonical_packet_sha256(reordered),
                         corrections.canonical_packet_sha256(self.old))
        with patch.object(corrections, 'REVIEWED_SUPPORT_LABELS', self.binding()):
            for bad in (None, [], {'entries': float('nan')}, {'entries': object()}):
                self.assertIs(self.correct(bad), bad)

    def test_choose_still_rebases_source_and_prefers_cloud_edition(self):
        with TemporaryDirectory() as td:
            source = Path(td) / 'source.html'
            source.write_text('<html><body><p>サポート</p><p>原文</p></body></html>', encoding='utf-8')
            old = packet(source)
            old['entries'][0]['ru'] = 'кролля'
            old['entries'][1]['ru'] = 'Сохранённый текст'
            retained = copy.deepcopy(old)
            with patch.object(corrections, 'REVIEWED_SUPPORT_LABELS', self.binding(old, (0,))):
                match, status = review.choose([(old, None, 'legacy')], source, self.raw,
                                              page_id=self.page_id)
                self.assertEqual(status, 'translated')
                self.assertEqual(match[0]['entries'][0]['ru'], 'Поддержка')
                self.assertEqual(match[0]['entries'][1], old['entries'][1])
                self.assertEqual(old, retained)
                cloud = copy.deepcopy(old)
                cloud['entries'][0]['ru'] = 'Проверенная облачная редакция'
                match, status = review.choose([(old, None, 'legacy'),
                                              (cloud, self.raw, 'editorial/batch-123')],
                                             source, self.raw, page_id=self.page_id)
                self.assertEqual(status, 'translated')
                self.assertEqual(match[0]['entries'][0]['ru'], 'Проверенная облачная редакция')
                source.write_text('<html><body><p>別の原文</p><p>原文</p></body></html>', encoding='utf-8')
                self.assertEqual(review.choose([(old, None, 'legacy')], source, self.raw,
                                               page_id=self.page_id)[1], 'no-compatible-edition')


if __name__ == '__main__':
    unittest.main()
