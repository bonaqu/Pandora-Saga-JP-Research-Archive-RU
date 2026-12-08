import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from finalize_official_header_typography import restore_original_alpha

class HeaderAlphaTests(unittest.TestCase):
    def fixture(self):
        original=bytes([10,20,30,127]*6)
        previous=bytearray(original);previous[0:4]=bytes([50,60,70,201])
        trial=bytearray(previous);trial[8:11]=bytes([90,91,92])
        return original,bytes(previous),trial

    def test_restores_all_alpha_and_keeps_non_logo_rgb(self):
        o,p,t=self.fixture();out,n=restore_original_alpha(o,p,bytes(t),3,2,[2,0,3,1])
        self.assertEqual(n,1)
        self.assertEqual(out[3::4],o[3::4])
        self.assertEqual(out[:3],p[:3])
        self.assertEqual(out[8:11],t[8:11])

    def test_non_logo_changes_rejected(self):
        for byte in (0,3,23):
            o,p,t=self.fixture();t[byte]^=1
            with self.subTest(byte=byte),self.assertRaisesRegex(ValueError,'non-logo'):
                restore_original_alpha(o,p,bytes(t),3,2,[2,0,3,1])

    def test_logo_alpha_and_invalid_dimensions_rejected(self):
        o,p,t=self.fixture();t[11]^=1
        with self.assertRaisesRegex(ValueError,'logo alpha'):
            restore_original_alpha(o,p,bytes(t),3,2,[2,0,3,1])
        for bad in ([2,0,4,1],[2,0,2,1]):
            with self.assertRaises(ValueError):restore_original_alpha(o,p,bytes(t),3,2,bad)
        with self.assertRaisesRegex(ValueError,'buffer size'):
            restore_original_alpha(o,p,t[:-1],3,2,[2,0,3,1])

if __name__=='__main__':unittest.main()
