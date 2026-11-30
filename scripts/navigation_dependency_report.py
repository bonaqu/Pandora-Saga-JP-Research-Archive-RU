"""Rank missing official HTML navigation targets from verified private assembly.

Only existing eligible queue entries; no network or new URLs.
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile
from assemble_wayback import file_hash, member, MAX_RECORD
from cloud_wayback import skip, within, unrelated_game_asset
from import_common import original

SCOPE='pandorasaga.com/'

def priorities(archive,state,run_id):
    if not re.fullmatch(r'\d+',run_id):raise ValueError('invalid run ID')
    private=set(state.get('privateTargets',[]))
    eligible={q['url'] for q in state['queue'].values() if q['scope']==SCOPE and q['kind']=='page' and q['status'] in ('pending','retry') and urlsplit(q['url']).hostname=='pandorasaga.com' and original(q['url'])==q['url'] and not skip(q['url']) and q['url'] not in private and not unrelated_game_asset(q['url']) and within(q['url'],SCOPE,'page')}
    counts=Counter();pages=0
    with ZipFile(archive) as z:
        scopes=[]
        for name in z.namelist():
            if re.fullmatch(r'raw_import/[^/]+/manifest\.json',name):
                manifest=json.loads(member(z,name,MAX_RECORD))
                if manifest['scope']==SCOPE:scopes.append(name.rsplit('/',1)[0])
        if len(scopes)!=1:raise ValueError('missing or ambiguous official scope')
        prefix=scopes[0]+'/clean/'
        rows=json.loads(member(z,prefix+'clean-manifest.json',MAX_RECORD))['files']
        seen=set()
        for row in rows:
            if not (row['path'].startswith('pages/') and row['path'].endswith('.html')):continue
            if row['path'] in seen:raise ValueError('duplicate HTML path')
            seen.add(row['path']);pages+=1
            counts.update(set(row['unresolvedLinks']) & eligible)
    rows=[{'url':u,'referenceCount':n} for u,n in sorted(counts.items(),key=lambda x:(-x[1],x[0])) if n>=5]
    return {'version':1,'sourceRunId':run_id,'assemblySha256':file_hash(archive),'method':'Distinct official HTML pages with an exact unresolved official page URL. Eligible pending/retry page targets only, minimum five pages; excludes private targets.','officialHtmlChecked':pages,'rows':rows}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,required=True);p.add_argument('--state',type=Path,required=True);p.add_argument('--run-id',required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();d=priorities(a.archive,json.loads(a.state.read_text(encoding='utf-8')),a.run_id)
    with a.output.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2);f.write('\n')
    print('Official pages:',d['officialHtmlChecked'],'navigation targets:',len(d['rows']))
if __name__=='__main__':main()
