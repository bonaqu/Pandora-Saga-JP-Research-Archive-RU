"""Count missing official visual URLs, including dependencies of restored CSS.

Private offline assembly + public checkpoint in; aggregate URL priorities out.
No content copying, new URLs, network calls, or status changes.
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
from import_common import css_refs, IMAGE_SUFFIXES
from assemble_wayback import file_hash, member, MAX_RECORD

SCOPE='pandorasaga.com/'
SUFFIXES=IMAGE_SUFFIXES|{'.css','.woff','.woff2','.ttf'}

def visual_url(u):
    p=urlsplit(u)
    return p.scheme in ('http','https') and p.hostname=='pandorasaga.com' and Path(p.path).suffix.lower() in SUFFIXES

def relative_path(source,target):
    p=urlsplit(target)
    if p.scheme or p.netloc or not p.path or p.path.startswith('/'):return None
    dest=posixpath.normpath(posixpath.join(posixpath.dirname(source),p.path))
    return dest if dest.startswith('assets/') else None

def priorities(archive,state,run_id):
    if not re.fullmatch(r'\d+',run_id):raise ValueError('invalid run ID')
    eligible={q['url'] for q in state['queue'].values() if q['scope']==SCOPE and q['kind']=='asset' and q['status'] in ('pending','retry') and visual_url(q['url'])}
    direct=Counter();transitive=Counter();total=Counter();pages=0
    with ZipFile(archive) as z:
        scopes=[]
        for name in z.namelist():
            if re.fullmatch(r'raw_import/[^/]+/manifest\.json',name):
                manifest=json.loads(member(z,name,MAX_RECORD))
                if manifest['scope']==SCOPE:scopes.append(name.rsplit('/',1)[0])
        if len(scopes)!=1:raise ValueError('missing or ambiguous official scope')
        prefix=scopes[0]+'/clean/'
        rows=json.loads(member(z,prefix+'clean-manifest.json',MAX_RECORD))['files']
        bypath={r['path']:r for r in rows}
        if len(bypath)!=len(rows):raise ValueError('duplicate clean paths')
        css={p:r for p,r in bypath.items() if p.endswith('.css') and p.startswith('assets/')}
        graph={p:{dest for ref in css_refs(member(z,prefix+p,MAX_RECORD).decode('utf-8')) if (dest:=relative_path(p,ref)) in css} for p in css}
        for p,row in bypath.items():
            if not (p.startswith('pages/') and p.endswith('.html')):continue
            pages+=1
            doc=BeautifulSoup(member(z,prefix+p,MAX_RECORD),'html.parser')
            current={dest for t in doc.select('link[rel=stylesheet][href]') if (dest:=relative_path(p,t['href'])) in css}
            for t in doc.find_all('style'):
                current.update(dest for ref in css_refs(t.get_text()) if (dest:=relative_path(p,ref)) in css)
            seen=set();via=set()
            while current:
                node=current.pop()
                if node in seen:continue
                seen.add(node);via.update(css[node]['unresolvedLinks']);current.update(graph[node]-seen)
            first=set(row['unresolvedLinks']) & eligible
            second=via & eligible
            direct.update(first);transitive.update(second);total.update(first|second)
    rows=[{'url':u,'referenceCount':n,'directPages':direct[u],'cssDependentPages':transitive[u]} for u,n in sorted(total.items(),key=lambda x:(-x[1],x[0])) if n>=5]
    return {'version':1,'sourceRunId':run_id,'assemblySha256':file_hash(archive),'method':'Distinct official HTML pages with an exact missing visual URL, directly or through restored local CSS dependencies. Union per page; cycles are visited once. Eligible pending/retry URLs only, minimum five pages.','officialHtmlChecked':pages,'rows':rows}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,required=True);p.add_argument('--state',type=Path,required=True);p.add_argument('--run-id',required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();d=priorities(a.archive,json.loads(a.state.read_text(encoding='utf-8')),a.run_id)
    with a.output.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2);f.write('\n')
    print('Official pages:',d['officialHtmlChecked'],'priorities:',len(d['rows']))
if __name__=='__main__':main()
