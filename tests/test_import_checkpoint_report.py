import hashlib
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from checkpoint_report import bind_report,report_match
from cloud_progress import snapshot

class CheckpointReportTests(unittest.TestCase):
    def test_exact_bytes_and_legacy(self):
        with TemporaryDirectory() as td:
            root=Path(td)
            state=root/'state.json'
            report=root/'report.json'
            q={'status':'pending','kind':'page','url':'https://example.jp/a'}
            doc={'version':1,'queue':{'a':q},'verifiedScopes':[],'index':{}}
            state.write_text(json.dumps(doc),encoding='utf-8')
            p={'queueAfter':1,'statusCounts':{'pending':1},'sealedRun':'123','cleanPages':0}
            report.write_text(json.dumps(p),encoding='utf-8')
            editorial={'groups':[],'asOf':'2026-11-30'}
            def cloud():return snapshot(root,{},editorial)['cloud']
            self.assertEqual(cloud()['reportMatchMode'],'legacy-counts-only')
            self.assertFalse(cloud()['reportMatchesCheckpoint'])
            self.assertTrue(bind_report(state,report))
            self.assertEqual(json.loads(report.read_bytes())['stateSha256'],hashlib.sha256(state.read_bytes()).hexdigest())
            self.assertEqual(cloud()['reportMatchMode'],'sha256')
            self.assertEqual(cloud()['runId'],'123')
            doc['queue']['a']['url']='https://example.jp/b'
            state.write_text(json.dumps(doc),encoding='utf-8')
            self.assertEqual(cloud()['reportMatchMode'],'mismatch')
            self.assertIsNone(cloud()['runId'])
            self.assertFalse(cloud()['reportMatchesCheckpoint'])
            p['queueAfter']=2
            report.write_text(json.dumps(p),encoding='utf-8')
            with self.assertRaises(ValueError):bind_report(state,report)
            report.unlink()
            self.assertFalse(bind_report(state,report))
            self.assertEqual(cloud()['reportMatchMode'],'missing')

if __name__=='__main__':unittest.main()
