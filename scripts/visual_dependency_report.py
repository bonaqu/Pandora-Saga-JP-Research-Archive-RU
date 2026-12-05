"""Count missing official visual URLs, including dependencies of restored CSS.

Private offline assembly + public checkpoint in; aggregate URL priorities out.
No content copying, new URLs, network calls, or status changes.
"""
import argparse
import json
import posixpath
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile
from bs4 import BeautifulSoup
from import_common import css_refs, decode, original, IMAGE_SUFFIXES
from assemble_wayback import file_hash, member, MAX_RECORD

SCOPE='pandorasaga.com/'
SUFFIXES=IMAGE_SUFFIXES|{'.css','.woff','.woff2','.ttf'}
STATIC_COMPOUND=re.compile(r'(?:\*|html|body|(?:[.#][A-Za-z_][A-Za-z0-9_-]*)+)')

def visual_url(u):
    p=urlsplit(u)
    return p.scheme in ('http','https') and p.hostname=='pandorasaga.com' and Path(p.path).suffix.lower() in SUFFIXES

def relative_path(source,target):
    p=urlsplit(target)
    if p.scheme or p.netloc or not p.path or p.path.startswith('/'):return None
    dest=posixpath.normpath(posixpath.join(posixpath.dirname(source),p.path))
    return dest if dest.startswith('assets/') else None

def flat_style_rules(text):
    """Parse only flat rules; unsupported syntax keeps the old conservative weight.

    Quotes and comments are scanned before braces/semicolons. Nested/conditional
    blocks, escaped syntax and at-rules with blocks are deliberately not inferred.
    This is selector evidence, never a CSS cascade or visibility calculation.
    """
    rules=[];buffer=[];selector=None;quote=None;i=0
    while i<len(text):
        c=text[i]
        if quote:
            buffer.append(c)
            if c=='\\':
                i+=1
                if i>=len(text):return None
                buffer.append(text[i])
            elif c==quote:quote=None
        elif text.startswith('/*',i):
            end=text.find('*/',i+2)
            if end<0:return None
            # A comment can split a compound selector without creating a
            # descendant combinator (.box/**/.wide). Never invent whitespace.
            if selector is None and ''.join(buffer).strip():return None
            buffer.append(' ');i=end+1
        elif c in ('"',"'"):
            quote=c;buffer.append(c)
        elif c=='\\':
            # Escaped delimiters/selectors are outside this deliberately narrow parser.
            return None
        elif c=='{':
            if selector is not None:return None
            selector=''.join(buffer).strip();buffer=[]
            if not selector or selector.startswith('@'):return None
        elif c=='}':
            if selector is None:return None
            rules.append((selector,''.join(buffer)));buffer=[];selector=None
        elif c==';' and selector is None:
            statement=''.join(buffer).strip();buffer=[]
            if statement and not re.match(r'^@(charset|import)\s',statement,re.I):return None
        else:buffer.append(c)
        i+=1
    return rules if quote is None and selector is None and not ''.join(buffer).strip() else None

def css_selector_evidence(z,root,manifest,clean_rows):
    """Map missing URLs to original static selectors, retaining unknown fallbacks."""
    records={r['clean']:r for r in manifest.get('records',{}).values()
             if r.get('format')=='css' and r.get('clean')}
    evidence={}
    for path,row in clean_rows.items():
        unresolved=set(row['unresolvedLinks']);selectors=defaultdict(set)
        uncertain=set(unresolved);rec=records.get(path)
        if rec and rec.get('raw') and rec.get('actual'):
            text,_=decode(member(z,root+rec['raw'],MAX_RECORD),rec.get('charset'))
            rules=flat_style_rules(text)
            if rules is not None:
                covered=set();dynamic=set()
                for selector,body in rules:
                    refs={u for ref in css_refs(body) if (u:=original(ref,rec['actual'])) in unresolved}
                    covered.update(refs)
                    # Restrict nonmatch evidence to class/id compounds (plus
                    # html/body, which our cleaner always creates, and *).
                    # Browser-created tbody/other HTML normalization can change
                    # structural relationships; html.parser is not a browser DOM.
                    choices=[s.strip() for s in selector.split(',')]
                    if not all(s and STATIC_COMPOUND.fullmatch(s) for s in choices):
                        dynamic.update(refs);continue
                    try:BeautifulSoup('','html.parser').select(selector)
                    except Exception:
                        dynamic.update(refs);continue
                    for u in refs:selectors[u].add(selector)
                uncertain=(unresolved-covered)|dynamic
        evidence[path]=(selectors,uncertain)
    return evidence

def case_relaxed_match(doc,selector):
    """Keep a conservative fallback for quirks-mode class/id case folding."""
    for choice in selector.split(','):
        parts=re.findall(r'([.#])([A-Za-z_][A-Za-z0-9_-]*)',choice)
        if not parts:continue
        for node in doc.find_all(True):
            classes={value.lower() for value in node.get('class',[])}
            ident=str(node.get('id','')).lower()
            if all(value.lower() in classes if kind=='.' else value.lower()==ident for kind,value in parts):return True
    return False

def priorities(archive,state,run_id):
    if not re.fullmatch(r'\d+',run_id):raise ValueError('invalid run ID')
    eligible={q['url'] for q in state['queue'].values() if q['scope']==SCOPE and q['kind']=='asset' and q['status'] in ('pending','retry') and visual_url(q['url'])}
    direct=Counter();transitive=Counter();total=Counter();matched=Counter();unknown=Counter();weighted=Counter();pages=0
    with ZipFile(archive) as z:
        scopes=[]
        for name in z.namelist():
            if re.fullmatch(r'raw_import/[^/]+/manifest\.json',name):
                manifest=json.loads(member(z,name,MAX_RECORD))
                if manifest['scope']==SCOPE:scopes.append((name.rsplit('/',1)[0],manifest))
        if len(scopes)!=1:raise ValueError('missing or ambiguous official scope')
        root,manifest=scopes[0];root+='/'
        prefix=root+'clean/'
        rows=json.loads(member(z,prefix+'clean-manifest.json',MAX_RECORD))['files']
        bypath={r['path']:r for r in rows}
        if len(bypath)!=len(rows):raise ValueError('duplicate clean paths')
        css={p:r for p,r in bypath.items() if p.endswith('.css') and p.startswith('assets/')}
        evidence=css_selector_evidence(z,root,manifest,css)
        graph={p:{dest for ref in css_refs(member(z,prefix+p,MAX_RECORD).decode('utf-8')) if (dest:=relative_path(p,ref)) in css} for p in css}
        for p,row in bypath.items():
            if not (p.startswith('pages/') and p.endswith('.html')):continue
            pages+=1
            doc=BeautifulSoup(member(z,prefix+p,MAX_RECORD),'html.parser')
            current={dest for t in doc.select('link[rel=stylesheet][href]') if (dest:=relative_path(p,t['href'])) in css}
            for t in doc.find_all('style'):
                current.update(dest for ref in css_refs(t.get_text()) if (dest:=relative_path(p,ref)) in css)
            seen=set();via=set();hits=set();uncertain=set()
            while current:
                node=current.pop()
                if node in seen:continue
                seen.add(node);via.update(css[node]['unresolvedLinks']);current.update(graph[node]-seen)
                selectors,fallback=evidence[node];uncertain.update(fallback)
                for url,choices in selectors.items():
                    if any(doc.select_one(selector) is not None for selector in choices):hits.add(url)
                    elif any(case_relaxed_match(doc,selector) for selector in choices):uncertain.add(url)
            first=set(row['unresolvedLinks']) & eligible
            second=via & eligible
            direct.update(first);transitive.update(second);total.update(first|second)
            matched.update(hits & eligible);unknown.update(uncertain & eligible)
            weighted.update(first|((hits|uncertain)&eligible))
    rows=[{'url':u,'referenceCount':n,'directPages':direct[u],'cssDependentPages':transitive[u],
           'selectorMatchedPages':matched[u],'cssUncertainPages':unknown[u],'priorityReferenceCount':weighted[u]}
          for u,n in sorted(total.items(),key=lambda x:(-weighted[x[0]],-x[1],x[0])) if n>=5]
    return {'version':2,'sourceRunId':run_id,'assemblySha256':file_hash(archive),'method':'Distinct official HTML pages with an exact missing visual URL, directly or through restored local CSS dependencies. referenceCount retains the dependency union; priorityReferenceCount counts the per-page union of direct references, original static CSS selector matches and conservative unknown CSS fallbacks. Only simple class/id compounds and guaranteed html/body/* selectors can establish nonmatches. Structural, dynamic, conditional, unparsed, import/font and possible quirks-mode case-folding rules retain the fallback. Selector matches do not establish visibility or cascade. Cycles are visited once. Eligible pending/retry URLs only; dependency rows require five pages and only priorityReferenceCount >= 5 receives extra queue priority.','officialHtmlChecked':pages,'rows':rows}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,required=True);p.add_argument('--state',type=Path,required=True);p.add_argument('--run-id',required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();d=priorities(a.archive,json.loads(a.state.read_text(encoding='utf-8')),a.run_id)
    with a.output.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2);f.write('\n')
    print('Official pages:',d['officialHtmlChecked'],'priorities:',len(d['rows']))
if __name__=='__main__':main()
