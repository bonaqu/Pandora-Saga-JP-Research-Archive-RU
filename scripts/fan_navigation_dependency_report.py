"""Rank missing internal fan-site pages from a verified private assembly.

Only existing public page targets in the exact source scope are considered.
No network, queue additions, capture changes or private text in the result.
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile
from assemble_wayback import file_hash, member, MAX_RECORD
from cloud_wayback import capture_order, fan_navigation_eligible


def route(url):
    parts=urlsplit(url)
    return parts.netloc,parts.path,parts.query


def priorities(archive,state,run_id):
    if not re.fullmatch(r'\d+',run_id):raise ValueError('invalid run ID')
    private=set(state.get('privateTargets',[]))
    eligible={(q['scope'],q['url']):(ident,q) for ident,q in state['queue'].items()
              if fan_navigation_eligible(q,private)}
    counts=Counter();scope_pages=Counter();captured_routes={};pages=0;scopes=set();seen=set()
    with ZipFile(archive) as z:
        for name in z.namelist():
            if not re.fullmatch(r'raw_import/[^/]+/manifest\.json',name):continue
            manifest=json.loads(member(z,name,MAX_RECORD));scope=manifest['scope']
            if scope=='pandorasaga.com/':continue
            prefix=name.rsplit('/',1)[0]+'/clean/'
            rows=json.loads(member(z,prefix+'clean-manifest.json',MAX_RECORD))['files']
            for row in rows:
                path=row['path']
                if not (path.startswith('pages/') and path.endswith('.html')):continue
                identity=prefix+path
                if identity in seen:raise ValueError('duplicate HTML path')
                seen.add(identity);pages+=1;scopes.add(scope);scope_pages[scope]+=1
                captured_routes.setdefault(scope,set()).add(route(row['url']))
                counts.update({(scope,url) for url in row['unresolvedLinks']} & eligible.keys())
    rows=[{'scope':s,'url':u,'referenceCount':n}
          for (s,u),n in sorted(counts.items(),key=lambda x:(-x[1],x[0])) if n>=2]
    coverage=[]
    for scope in sorted(scopes):
        if scope_pages[scope]!=1:continue
        candidates=[(s,u) for (s,u),n in counts.items()
                    if s==scope and n==1 and eligible[(s,u)][1]['priority']>5]
        # A scheme-only alternative is still eligible, but a different linked
        # route is a better first coverage attempt. This never changes the queue.
        candidates.sort(key=lambda identity:(route(identity[1]) in captured_routes[scope],
                                              capture_order(eligible[identity],page_bonus=False)))
        coverage.extend({'scope':s,'url':u,'referenceCount':1,'sourcePageCount':1}
                        for s,u in candidates[:2])
    return {'version':2,'sourceRunId':run_id,'assemblySha256':file_hash(archive),
            'method':'Distinct non-official HTML pages with an exact missing internal page URL in the same scope. Existing public pending/retry page targets only; rows require at least two source pages. Separate coverageRows retain at most two non-root targets per scope with one captured HTML, preferring different routes before scheme-only alternatives. Coverage reference counts remain one; no cross-account URLs, private targets or new discoveries.',
            'nonOfficialHtmlChecked':pages,'nonOfficialScopesChecked':len(scopes),'rows':rows,
            'coverageRows':coverage}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,required=True);p.add_argument('--state',type=Path,required=True)
    p.add_argument('--run-id',required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();d=priorities(a.archive,json.loads(a.state.read_text(encoding='utf-8')),a.run_id)
    with a.output.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2);f.write('\n')
    print('Non-official pages:',d['nonOfficialHtmlChecked'],'scopes:',d['nonOfficialScopesChecked'],'navigation targets:',len(d['rows']),'coverage targets:',len(d['coverageRows']),'coverage scopes:',len({r['scope'] for r in d['coverageRows']}))


if __name__=='__main__':main()
