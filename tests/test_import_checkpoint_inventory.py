import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from cloud_progress import checkpoint_inventory

class CheckpointInventoryTests(unittest.TestCase):
    def test_hash_aliases_and_unassembled_runs(self):
        def row(fmt,digest,run,retained=True,status='accepted'):
            return dict(format=fmt,sha256=digest,retainedRun=run,retained=retained,status=status)
        rows=[
            row('html','a'*64,'100'),
            row('html','a'*64,'200'),
            row('html','b'*64,'200'),
            row('css','c'*64,'200'),
            row('css','c'*64,'300',False),
            row('image','bad','300'),
            row('html',None,None),
            row('image','d'*64,'400',status='pending'),
        ]
        inv=checkpoint_inventory(rows,['100'])
        self.assertEqual(inv['distinctRecordedPayloadsByFormat'],{'html':2,'css':1})
        self.assertEqual(inv['acceptedWithoutValidHashByFormat'],{'html':1,'image':1})
        self.assertEqual(inv['retainedOutsideAssemblyByFormat'],{'html':2,'css':1,'image':1})
        self.assertEqual(inv['retainedOutsideAssemblyRunCount'],2)
        self.assertEqual(inv['retainedWithoutValidRun'],1)
        self.assertNotIn('a'*64,str(inv))
        self.assertEqual(checkpoint_inventory([],[])['retainedOutsideAssemblyRunCount'],0)

if __name__=='__main__':unittest.main()
