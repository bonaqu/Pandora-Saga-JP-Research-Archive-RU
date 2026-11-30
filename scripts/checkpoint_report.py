"""Bind the aggregate crawl report to the exact final checkpoint bytes."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

def report_match(state_bytes,report,queue_size,status_counts):
    if report.get('queueAfter')!=queue_size or report.get('statusCounts')!=status_counts:
        return 'mismatch'
    if 'stateSha256' not in report:
        return 'legacy-counts-only'
    if report['stateSha256']!=hashlib.sha256(state_bytes).hexdigest():
        return 'mismatch'
    return 'sha256'

def bind_report(state_path,report_path):
    if not state_path.is_file() or not report_path.is_file():
        return False
    raw=state_path.read_bytes()
    state=json.loads(raw)
    report=json.loads(report_path.read_bytes())
    queue=state['queue']
    if state['version']!=1 or not isinstance(queue,dict):
        raise ValueError('Invalid checkpoint')
    counts=dict(Counter(q['status'] for q in queue.values()))
    if report.get('queueAfter')!=len(queue) or report.get('statusCounts')!=counts:
        raise ValueError('Report counters do not match checkpoint')
    report['stateSha256']=hashlib.sha256(raw).hexdigest()
    tmp=report_path.with_suffix('.tmp')
    tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    tmp.replace(report_path)
    return True

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state',type=Path,required=True)
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args()
    print('Checkpoint report bound' if bind_report(args.state,args.report) else 'No current report to bind')

if __name__=='__main__':main()
