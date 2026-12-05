"""Rank missing static resources on non-official pages from a verified assembly.

Match existing queue entries by exact scope and URL; never discover new URLs.
"""
import argparse
import json
import posixpath
import re
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile
from bs4 import BeautifulSoup
from assemble_wayback import file_hash, member, MAX_RECORD
from import_common import CSS_URL, CSS_IMPORT, css_refs, decode, digest, original
from cloud_wayback import fan_visual_eligible

OFFICIAL='pandorasaga.com/'
ICON_RELS={'icon','shortcut','apple-touch-icon'}
REFERENCE_ATTRS={'href','src','poster','background','srcset','style','rel'}
CSS_URL_IMPORT=re.compile(r'@import\s+'+CSS_URL.pattern,re.I)
COLOR_GRADIENT=re.compile(r'\bprogid\s*:\s*DXImageTransform\.Microsoft\.gradient\s*\(([^()]*)\)',re.I)


def mask_color_only_gradients(text):
    # This one documented legacy signature contains colors and orientation,
    # never a resource. All other progid expressions remain unknown below.
    # https://learn.microsoft.com/en-us/previous-versions/windows/internet-explorer/ie-developer/platform-apis/ms532997(v=vs.85)
    def replace(match):
        parts=match[1].split(',');values={}
        if len(parts)!=3:return match[0]
        for part in parts:
            arg=re.fullmatch(r'\s*(startColorstr|endColorstr|GradientType)\s*=\s*(.*?)\s*',part,re.I)
            if not arg or arg[1].lower() in values:return match[0]
            values[arg[1].lower()]=arg[2]
        if set(values)!={'startcolorstr','endcolorstr','gradienttype'} or values['gradienttype'] not in ('0','1'):return match[0]
        if any(not re.fullmatch(r'''(["'])#[0-9a-f]{6}(?:[0-9a-f]{2})?\1''',values[key],re.I)
               for key in ('startcolorstr','endcolorstr')):return match[0]
        return ' '*len(match[0])
    return COLOR_GRADIENT.sub(replace,text)


def css_without_comments(text):
    out=[];i=0;quote=None;uncertain=False
    while i<len(text):
        c=text[i]
        if quote:
            out.append(c)
            if c=='\\' and i+1<len(text):i+=1;out.append(text[i])
            elif c==quote:quote=None
        elif c in ('"',"'"):quote=c;out.append(c)
        elif text[i:i+2]=='/*':
            end=text.find('*/',i+2)
            if end<0:return ''.join(out),True
            before=text[i-1:i];after=text[end+2:end+3]
            if before and after and re.fullmatch(r'[\w-]',before) and re.fullmatch(r'[\w-]',after):uncertain=True
            out.append(' '*(end+2-i));i=end+1
        else:out.append(c)
        i+=1
    return ''.join(out),uncertain or bool(quote)


def css_reference_evidence(text,base):
    """Keep the old weight if a CSS resource expression is not understood."""
    refs=list(css_refs(text));other=set();uncertain=False
    for ref in refs:
        if '\\' in ref or any(c in ref for c in '()') or any(ord(c)<32 for c in ref):uncertain=True
        if u:=original(ref,base):other.add(u)
    remainder,comments_uncertain=css_without_comments(CSS_URL.sub('',CSS_URL_IMPORT.sub('',CSS_IMPORT.sub('',text))))
    remainder=mask_color_only_gradients(remainder)
    # IE's image loader accepts src='...' outside url(), including a quoted
    # -ms-filter value. Its historical resource use is not head-only evidence.
    # Keep unparsed legacy filter strings too: their function names can be
    # CSS-escaped inside a quoted -ms-filter value, before strings are masked.
    legacy_image_loader=bool(re.search(r'\b(?:AlphaImageLoader\s*\(|progid\s*:)',remainder,re.I))
    # Quoted glyph escapes (e.g. icon-font content) are not URL escapes. Unknown
    # functions accepting bare URL strings and escaped function names are not
    # evidence that a resource is used exclusively by head icons.
    remainder=re.sub(r'''"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*' ''', '', remainder,flags=re.X)
    parts=re.split(r'([:;{}(),])',remainder)
    escaped_function=any(parts[i]=='(' and '\\' in parts[i-1] for i in range(1,len(parts),2))
    escaped_at_rule=any('@' in part and '\\' in part for part in re.split(r'[;{}]',remainder))
    uncertain|=(comments_uncertain or '"' in remainder or "'" in remainder or
                bool(re.search(r'\b(?:image-set|src|image)\s*\(|@import\b',remainder,re.I)) or
                escaped_function or escaped_at_rule or legacy_image_loader)
    return other,uncertain


class RawReferences(HTMLParser):
    """Read explicit raw URL consumers, before cleaning removes their values."""
    def __init__(self,base):
        super().__init__(convert_charrefs=True)
        self.base=base;self.icons=set();self.other=set();self.uncertain=False
        self.heads=0;self.in_head=False;self.closed_head=False;self.in_style=False;self.style=[]

    def reference(self,value,icon=False):
        if not isinstance(value,str):return
        if '\\' in value or any(ord(c)<32 for c in value):self.uncertain=True
        if u:=original(value,self.base):(self.icons if icon else self.other).add(u)

    def css(self,text):
        refs,uncertain=css_reference_evidence(text,self.base)
        self.other.update(refs);self.uncertain|=uncertain

    def handle_starttag(self,tag,attrs):
        names=[k for k,_ in attrs]
        if any(names.count(k)>1 for k in REFERENCE_ATTRS):self.uncertain=True
        values=dict(attrs)
        if tag=='head':
            self.heads+=1
            if self.in_head or self.closed_head:self.uncertain=True
            self.in_head=True
        elif tag=='body' and self.in_head:self.uncertain=True
        elif tag=='base':self.uncertain=True
        if tag=='style':self.in_style=True;self.style=[]
        rel=set((values.get('rel') or '').lower().split())
        icon=(tag=='link' and self.in_head and rel<=ICON_RELS and bool(rel&{'icon','apple-touch-icon'}))
        for key,value in attrs:
            if not isinstance(value,str):continue
            if key=='style':self.css(value)
            elif key=='srcset':
                # Commas may be part of a candidate URL, not separators. The
                # importer's simple split is not sufficient exclusivity proof.
                if ',' in value:self.uncertain=True
                for part in value.split(','):
                    fields=part.split()
                    if fields:self.reference(fields[0])
            elif key in ('href','src','poster','background'):
                self.reference(value,icon and key=='href')
            # A matching URL in another attribute is conservative evidence for
            # retaining its weight; do not infer that it is merely decorative.
            elif u:=original(value,self.base):self.other.add(u)

    def handle_endtag(self,tag):
        if tag=='head':
            if not self.in_head:self.uncertain=True
            self.in_head=False;self.closed_head=True
        elif tag=='style':
            self.css(''.join(self.style));self.style=[];self.in_style=False

    def handle_data(self,data):
        if self.in_style:self.style.append(data)

    def finish(self,text):
        self.feed(text);self.close()
        if self.heads!=1 or self.in_head or not self.closed_head or self.in_style or self.cdata_elem:self.uncertain=True
        return self


def raw_text(z,source,fmt):
    prefix,rec=source
    if not isinstance(rec,dict) or rec.get('status')!='downloaded' or rec.get('format')!=fmt or rec.get('parseError'):
        raise ValueError('raw record is not a verified source')
    raw=rec.get('raw');base=rec.get('actual')
    if (not isinstance(raw,str) or not raw.startswith('raw/') or '\\' in raw or '..' in raw.split('/') or
            not isinstance(base,str) or original(base)!=base):raise ValueError('ambiguous raw source path or base')
    data=member(z,prefix+raw,MAX_RECORD)
    if rec.get('sha256')!=digest(data):raise ValueError('raw source digest mismatch')
    return decode(data,rec.get('charset'))[0],base


def head_only_icons(z,scope,scope_sources,html_paths,css_paths,raw_sources):
    """Prove exclusivity across the scope; any uncertainty preserves all weights."""
    icons=set();other=set()
    try:
        # Every assembled HTML needs its own recorded raw source. Also inspect
        # retained raw HTML/CSS not selected as a clean page in this manifest.
        if any(not isinstance(raw_sources[p][1],dict) or raw_sources[p][1].get('format')!='html' for p in html_paths):return set()
        if any(not isinstance(raw_sources[p][1],dict) or raw_sources[p][1].get('format')!='css' for p in css_paths):return set()
        sources=list(scope_sources[scope])
        sources.extend(raw_sources[p] for p in css_paths)
        seen=set()
        for source in sources:
            prefix,rec=source
            if not isinstance(rec,dict):return set()
            fmt=rec.get('format')
            if fmt not in ('html','css'):continue
            identity=(prefix,rec.get('raw'),fmt,rec.get('actual'))
            if identity in seen:continue
            seen.add(identity);text,base=raw_text(z,source,fmt)
            if fmt=='html':
                refs=RawReferences(base).finish(text)
                if refs.uncertain:return set()
                icons.update(refs.icons);other.update(refs.other)
            else:
                refs,uncertain=css_reference_evidence(text,base)
                if uncertain:return set()
                other.update(refs)
    except (ValueError,TypeError,KeyError,UnicodeError,RecursionError):
        return set()
    return icons-other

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
        files={};owners={};raw_sources={};scope_sources=defaultdict(list)
        html_paths=defaultdict(set);reachable_css=defaultdict(set)
        for name in z.namelist():
            if not re.fullmatch(r'raw_import/[^/]+/manifest\.json',name):continue
            manifest=json.loads(member(z,name,MAX_RECORD));scope=manifest['scope']
            source_prefix=name.rsplit('/',1)[0]+'/'
            prefix=source_prefix+'clean/'
            records=manifest.get('records',{})
            if not isinstance(records,dict):records={}
            scope_sources[scope].extend((source_prefix,r) for r in records.values())
            rows=json.loads(member(z,prefix+'clean-manifest.json',MAX_RECORD))['files']
            for row in rows:
                path=prefix+row['path']
                if path in files:raise ValueError('duplicate clean path')
                files[path]=row;owners[path]=scope
                rec=records.get(row.get('url'))
                if not isinstance(rec,dict) or rec.get('clean')!=row['path']:rec=None
                raw_sources[path]=(source_prefix,rec)
                if '/clean/pages/' in path and path.endswith('.html'):html_paths[scope].add(path)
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
            reachable_css[scope].update(seen)
            first={(scope,u) for u in row['unresolvedLinks']} & eligible
            second={(scope,u) for u in via} & eligible
            direct.update(first);transitive.update(second);total.update(first|second)
        head_only={s:head_only_icons(z,s,scope_sources,html_paths[s],reachable_css[s],raw_sources) for s in scopes}
    rows=[{'scope':s,'url':u,'referenceCount':n,'directPages':direct[s,u],'cssDependentPages':transitive[s,u],
           'priorityReferenceCount':0 if u in head_only[s] and not transitive[s,u] else n}
          for (s,u),n in sorted(total.items(),key=lambda x:(-x[1],x[0])) if n>=2]
    return {'version':2,'sourceRunId':run_id,'assemblySha256':file_hash(archive),'method':'Raw distinct non-official HTML dependencies per exact scope and URL, directly or through restored local CSS; union per page, cycles visited once. Existing pending/retry queue only, minimum two pages. priorityReferenceCount preserves the raw count unless every recorded raw consumer in the scope proves an exclusively head-icon URL removed by the reader; any other use, CSS dependency or uncertainty keeps the full weight. No resource is removed from the normal queue.','nonOfficialHtmlChecked':pages,'nonOfficialScopesChecked':len(scopes),'rows':rows}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,required=True);p.add_argument('--state',type=Path,required=True);p.add_argument('--run-id',required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();d=priorities(a.archive,json.loads(a.state.read_text(encoding='utf-8')),a.run_id)
    with a.output.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2);f.write('\n')
    print('Non-official pages:',d['nonOfficialHtmlChecked'],'scopes:',d['nonOfficialScopesChecked'],'raw resources:',len(d['rows']),'priorities:',sum(r['priorityReferenceCount']>=2 for r in d['rows']))
if __name__=='__main__':main()
