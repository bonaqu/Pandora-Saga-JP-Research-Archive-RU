import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import repair_official_gold_typography as R

class GoldTypographyTests(unittest.TestCase):
    def test_inventory_and_hash_pins(self):
        rows=[{'id':i,'original':{'sha256':'a'*64}} for i in R.IDS]
        pin=R.L.sha(R.L.json_bytes(rows))
        with patch.object(R,'ROWS_SHA',pin):
            self.assertEqual(R.selected(list(reversed(rows))+[{'id':'other'}]),rows)
            for broken in (rows[:-1],rows+[rows[0]], [dict(r,original={}) for r in rows]):
                with self.assertRaises(ValueError):R.selected(broken)
    def test_wrong_font_rejected_before_render(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'not-font';p.write_bytes(b'wrong font')
            with self.assertRaisesRegex(ValueError,'Font differs'):R.validate_environment(p)
    def test_pins_are_distinct(self):
        pins=[R.BASE_SHA,R.ROWS_SHA,R.FONT_SHA,R.OUTPUT_MAP_SHA,R.OUTPUT_ZIP_SHA]
        self.assertEqual(len(set(pins)),len(pins))
        for p in pins:self.assertRegex(p,r'^[0-9a-f]{64}$')

if __name__=='__main__':unittest.main()
