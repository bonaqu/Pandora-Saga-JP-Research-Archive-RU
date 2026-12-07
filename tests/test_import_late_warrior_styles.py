import copy
import pathlib
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
from bs4 import BeautifulSoup
import clean_wayback_html as clean


class LateWarriorStylesTests(unittest.TestCase):
    def setUp(self):
        p = clean.OFFICIAL_LATE_WARRIOR
        self.rec = dict(requested=p['pageRequested'], actual=p['pageActual'],
                        timestamp=p['pageCapture'], sha256=p['pageSha256'],
                        status='downloaded', format='html')
        self.records = {x['url']: dict(requested=x['url'], actual=x['actual'],
                        timestamp=x['timestamp'], sha256=x['sha256'],
                        format=x['format'], clean=x['path'], status='downloaded')
                        for x in clean.OFFICIAL_LATE_DEPENDENCIES}
        self.records.update({url: dict(row, status='downloaded', format='css')
                             for url, row in clean.OFFICIAL_LATE_DISPLACED.items()})
        self.html = '<html><head><link rel="stylesheet" href="/css/style.css"><link rel="stylesheet" href="/img/main.css"><link rel="stylesheet" href="/img/other.css"></head><body><div id="header"></div><div class="job_war"></div></body></html>'

    def bindings(self, rec=None, records=None, html=None, valid_hash=True):
        # Synthetic HTML: mock only the raw digest; exact archived bytes are
        # checked separately in the private source-bound replay.
        with patch.object(clean, 'digest', return_value=self.rec['sha256'] if valid_hash else '0'*64):
            return clean.reviewed_late_warrior_stylesheets(b'fixture',
                self.rec if rec is None else rec,
                self.records if records is None else records,
                BeautifulSoup(self.html if html is None else html, 'html.parser'))

    def test_exact_pins_choose_only_two_links(self):
        rows = self.bindings()
        self.assertEqual([r['stylesheetOrdinal'] for r in rows], [1, 2])
        self.assertEqual([r['selectedUrl'] for r in rows], [
            'http://pandorasaga.com/img/main.css', 'http://pandorasaga.com/img/other.css'])
        self.assertTrue(all(r['dependencyCaptures'] == clean.OFFICIAL_LATE_DEPENDENCIES for r in rows))

    def test_changed_page_or_structure_is_not_aliased(self):
        for field in ('requested', 'actual', 'timestamp', 'sha256', 'status', 'format'):
            with self.subTest(field=field):
                self.assertEqual(self.bindings(rec=dict(self.rec, **{field: 'wrong'})), [])
        self.assertEqual(self.bindings(valid_hash=False), [])
        self.assertEqual(self.bindings(html=self.html.replace('job_war', 'other_job')), [])
        self.assertEqual(self.bindings(html=self.html.replace('/img/main.css', '/img/other.css')), [])

    def test_missing_or_changed_dependency_fails_closed(self):
        for url in [x['url'] for x in clean.OFFICIAL_LATE_DEPENDENCIES]:
            with self.subTest(url=url):
                rows = copy.deepcopy(self.records); del rows[url]
                self.assertEqual(self.bindings(records=rows), [])
                rows = copy.deepcopy(self.records); rows[url]['sha256'] = '0'*64
                self.assertEqual(self.bindings(records=rows), [])
        rows = copy.deepcopy(self.records)
        rows['https://pandorasaga.com/img/main.css']['sha256'] = '0'*64
        self.assertEqual(self.bindings(records=rows), [])

if __name__ == '__main__':
    unittest.main()
