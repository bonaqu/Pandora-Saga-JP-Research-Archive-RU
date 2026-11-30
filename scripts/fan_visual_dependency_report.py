"""Rank missing static resources on non-official pages from a verified assembly.

Match existing queue entries by exact scope and URL; never discover new URLs.
"""
import argparse
import json
import posixpath
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile
from bs4 import BeautifulSoup
from assemble_wayback import file_hash, member, MAX_RECORD
from import_common import css_refs, original
from cloud_wayback import fan_visual_eligible

OFFICIAL='pandorasaga.com/'

def local_path(source,target):
    p=urlsplit(target)
    if p.scheme or p.netloc or not p.path or p.path.startswith('/'):return None
    return posixpath.normpath(posixpath.join(posixpath.dirname(source),p.path))

def priorities(archive,state,run_id):
    if not re.fullmatch(r'\d+',run_id):raise ValueError('invalid run ID')
    private=set(state.get('privateTargets',[]))
    eligible={(q['scope'],q['url']) for q in state['queue'].values() if fan_visual_eligible(q,private)}
    direct=Counter();transitive=Counter();total=Counter();pages=0;scopes=set()
    with ZipFile(archive) as z:
        files={};owners={}
        for name in z.namelist():
            if not re.fullmatch(r'raw_import/[^/]+/manifest\.json',name):continue
            scope=json.loads(member(z,name,MAX_RECORD))['scope']
            prefix=name.rsplit('/',1)[0]+'/clean/'
            rows=json.loads(member(z,prefix+'clean-manifest.json',MAX_RECORD))['files']
            for row in rows:
                path=prefix+row['path']
                if path in files:raise ValueError('duplicate clean path')
                files[path]=row;owners[path]=scope
        css={p:r for p,r in files.items() if p.endswith('.css') and '/clean/assets/' in p}
        graph={p:{dest for ref in css_refs(member(z,p,MAX_RECORD).decode('utf-8')) if (dest:=local_path(p,ref)) in css} for p in css}
        for p,row in files.items():
            scope=owners[p]
            if scope==OFFICIAL or not ('/clean/pages/' in p and p.endswith('.html')):continue
            pages+=1;scopes.add(scope)
            doc=BeautifulSoup(member(z,p,MAX_RECORD),'html.parser')
            current={dest for t in doc.select('link[rel=stylesheet][href]') if (dest:=local_path(p,t['href'])) in css}
            for t in doc.find_all('style'):
                current.update(dest for ref in css_refs(t.get_text()) if (dest:=local_path(p,ref)) in css)
            seen=set();via=set()
            while current:
                node=current.pop()
                if node in seen:continue
                seen.add(node);via.update(css[node]['unresolvedLinks']);current.update(graph[node]-seen)
            first={(scope,u) for u in row['unresolvedLinks']} & eligible
            second={(scope,u) for u in via} & eligible
            direct.update(first);transitive.update(second);total.update(first|second)
    rows=[{'scope':s,'url':u,'referenceCount':n,'directPages':direct[s,u],'cssDependentPages':transitive[s,u]} for (s,u),n in sorted(total.items(),key=lambda x:(-x[1],x[0])) if n>=2]
    return {'version':1,'sourceRunId':run_id,'assemblySha256':file_hash(archive),'method':'Distinct non-official HTML pages per exact scope and eligible missing visual URL, directly or through restored local CSS dependencies. Union per page; cycles visited once. Existing pending/retry queue only, minimum two pages.','nonOfficialHtmlChecked':pages,'nonOfficialScopesChecked':len(scopes),'rows':rows}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,required=True);p.add_argument('--state',type=Path,required=True);p.add_argument('--run-id',required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();d=priorities(a.archive,json.loads(a.state.read_text(encoding='utf-8')),a.run_id)
    with a.output.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2);f.write('\n')
    print('Non-official pages:',d['nonOfficialHtmlChecked'],'scopes:',d['nonOfficialScopesChecked'],'priorities:',len(d['rows']))
if __name__=='__main__':main()
