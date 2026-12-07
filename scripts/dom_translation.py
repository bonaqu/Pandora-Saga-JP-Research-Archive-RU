"""Extract a translation packet; apply only reviewed, exact-node replacements."""
import argparse,json,re
from pathlib import Path
from bs4 import BeautifulSoup, NavigableString, Comment, Doctype
from import_common import digest,JP
ATTRS=('title','alt','aria-label','placeholder','label')
def nodes(soup):
    out=[]
    for t in soup.find_all(string=True):
        if isinstance(t,(Comment,Doctype)) or t.parent.name in ('style','script') or t.find_parent(attrs={'data-archive-credit':'true'}):continue
        if str(t).strip() and JP.search(str(t)):out.append(('text',t,None,str(t)))
    for t in soup.find_all(True):
        for k in (*ATTRS,*(['value'] if t.name=='input' and t.get('type','').lower() in ('button','submit','reset') else [])):
            v=t.get(k)
            if isinstance(v,str) and JP.search(v):out.append(('attr',t,k,v))
    return out
def structure(soup):
    return [(t.name,tuple(p.name for p in t.parents),tuple(sorted((k,str(v)) for k,v in t.attrs.items() if k not in ATTRS and not (k=='value' and t.name=='input') and not (k=='lang' and t.name=='html')))) for t in soup.find_all(True)]
def packet(path):
    raw=path.read_bytes();soup=BeautifulSoup(raw.decode('utf-8'),'html.parser')
    return {'version':1,'sha256':digest(raw),'entries':[{'id':i,'kind':k,'attribute':a,'source':v,'ru':None} for i,(k,t,a,v) in enumerate(nodes(soup))]}
def additional_text_nodes(soup,entries):
    """Bind reviewed non-Japanese text to every exact source occurrence.

    Additional text is opt-in; the legacy Japanese-node sequence is unchanged.
    All repeated occurrences must be listed, so a changed count cannot silently
    redirect a translation to a different identical label during rebase.
    """
    if not isinstance(entries,list):raise ValueError('Invalid additional text list')
    if not entries:return []
    requested={};ordered=[]
    for entry in entries:
        if not isinstance(entry,dict) or set(entry)!={'source','ru','occurrence'}:
            raise ValueError('Invalid additional text entry')
        source,ru,occurrence=entry['source'],entry['ru'],entry['occurrence']
        if (not isinstance(source,str) or not source.strip() or JP.search(source) or
            not isinstance(ru,str) or not ru.strip() or JP.search(ru) or
            type(occurrence) is not int or occurrence<0):
            raise ValueError('Invalid additional text source or translation')
        occurrences=requested.setdefault(source,set())
        if occurrence in occurrences:raise ValueError('Duplicate additional text occurrence')
        occurrences.add(occurrence);ordered.append((source,ru,occurrence))
    matches={source:[] for source in requested}
    for text in soup.find_all(string=True):
        if (isinstance(text,(Comment,Doctype)) or text.parent.name in ('style','script') or
            text.find_parent(attrs={'data-archive-credit':'true'})):continue
        if str(text) in matches:matches[str(text)].append(text)
    for source,occurrences in requested.items():
        if not matches[source] or occurrences!=set(range(len(matches[source]))):
            raise ValueError('Additional text source or occurrence count mismatch')
    return [(matches[source][occurrence],source,ru) for source,ru,occurrence in ordered]

def additional_attribute_nodes(soup,entries):
    """Bind optional non-Japanese UI attributes without touching account data.

    Every eligible occurrence of each exact (tag, attribute, source) identity
    must be reviewed. Links, resource paths, element IDs and input values other
    than button captions can never be selected through this extension.
    """
    if not isinstance(entries,list):raise ValueError('Invalid additional attribute list')
    if not entries:return []
    requested={};ordered=[]
    for entry in entries:
        if not isinstance(entry,dict) or set(entry)!={'tag','attribute','source','ru','occurrence'}:
            raise ValueError('Invalid additional attribute entry')
        tag,attribute,source,ru,occurrence=(entry[k] for k in ('tag','attribute','source','ru','occurrence'))
        if (not isinstance(tag,str) or not re.fullmatch(r'[a-z][a-z0-9-]*',tag) or
            attribute not in ATTRS and not (tag=='input' and attribute=='value') or
            not isinstance(source,str) or not source.strip() or JP.search(source) or
            not isinstance(ru,str) or not ru.strip() or JP.search(ru) or
            type(occurrence) is not int or occurrence<0):
            raise ValueError('Invalid additional attribute source or translation')
        identity=(tag,attribute,source)
        occurrences=requested.setdefault(identity,set())
        if occurrence in occurrences:raise ValueError('Duplicate additional attribute occurrence')
        occurrences.add(occurrence);ordered.append((identity,ru,occurrence))
    matches={identity:[] for identity in requested}
    for tag in soup.find_all(True):
        if (tag.name in ('script','style') or tag.find_parent(['script','style']) or
            tag.get('data-archive-credit')=='true' or tag.find_parent(attrs={'data-archive-credit':'true'})):continue
        for identity in requested:
            name,attribute,source=identity
            if tag.name!=name or tag.get(attribute)!=source:continue
            if attribute=='value' and tag.get('type','').lower() not in ('button','submit','reset'):continue
            matches[identity].append(tag)
    for identity,occurrences in requested.items():
        if not matches[identity] or occurrences!=set(range(len(matches[identity]))):
            raise ValueError('Additional attribute source or occurrence count mismatch')
    return [(matches[identity][occurrence],identity[1],ru) for identity,ru,occurrence in ordered]

def joined_label_nodes(soup, entries, groups):
    """Only explicit, exact two-part skill names; never merge description cells."""
    if not isinstance(groups, list):
        raise ValueError('Invalid joined label groups')
    if not groups:
        return set()
    ns = nodes(soup)
    if len(ns) != len(entries):
        raise ValueError('Joined label source node count changed')
    seen = set(); continuations = set()
    for group in groups:
        if not isinstance(group, dict) or set(group) not in ({'ids','sources','ru'}, {'ids','sources','ru','container'}):
            raise ValueError('Invalid joined label schema')
        ids, sources, ru = (group[k] for k in ('ids','sources','ru'))
        container = group.get('container','a')
        if (not isinstance(ids,list) or len(ids)!=2 or any(type(i) is not int or not 0<=i<len(ns) for i in ids)
                or ids[1]!=ids[0]+1 or seen.intersection(ids) or not isinstance(sources,list) or len(sources)!=2
                or not isinstance(ru,str) or not ru.strip() or JP.search(ru) or container not in ('a','td.sk1')):
            raise ValueError('Invalid joined label nodes')
        first, second = [ns[i] for i in ids]
        if any(n[0]!='text' or n[2] is not None for n in (first,second)) or [first[3],second[3]]!=sources:
            raise ValueError('Joined label source identity changed')
        parent=first[1].parent
        if second[1].parent is not parent:
            raise ValueError('Joined label crosses parent boundaries')
        if container=='a':
            if parent.name!='a' or parent.find_parent('td') is None:
                raise ValueError('Joined label is not a table link')
        elif parent.name!='td' or parent.attrs!={'class':['sk1']} or not parent.parent or parent.parent.name!='tr':
            raise ValueError('Joined label is not an explicit skill-name cell')
        content=list(parent.contents)
        if len(content) not in (3,4) or content[0] is not first[1] or content[2] is not second[1] or getattr(content[1],'name',None)!='br' or content[1].attrs or content[1].contents:
            raise ValueError('Joined label layout changed')
        if len(content)==4:
            marker=content[3]
            if (container!='a' or getattr(marker,'name',None)!='span' or marker.attrs!={'class':['color_redb']} or len(marker.contents)!=1 or str(marker.contents[0])!='*'):
                raise ValueError('Unexpected joined label suffix')
        for i,source,expected in zip(ids,sources,(ru,'')):
            e=entries[i]
            if (e.get('id'),e.get('kind'),e.get('attribute'),e.get('source'),e.get('ru'))!=(i,'text',None,source,expected) or e.get('retainJapanese'):
                raise ValueError('Joined label packet mismatch')
        seen.update(ids); continuations.add(ids[1])
    return continuations

def rebase_packet(old,path,allow_double_cr=False):
    """Reuse reviewed text only if ordered sources differ solely in CRLF/LF.
    The returned packet binds to the new HTML hash; apply still verifies DOM.
    This does not certify publication rights or matching original graphics.
    """
    def newline(v):
        # CRCRLF can be a duplicated CR from a legacy Windows text write.
        # Only accept this additional normalization by explicit reviewer opt-in.
        if allow_double_cr:v=v.replace('\r\r\n','\r\n')
        return v.replace('\r\n','\n').replace('\r','\n')
    if old.get('version')!=1 or not re.fullmatch(r'[0-9a-f]{64}',old.get('sha256','')):
        raise ValueError('invalid prior packet')
    fresh=packet(path)
    if len(old['entries'])!=len(fresh['entries']):raise ValueError('node count changed')
    groups=old.get('joinedLabels',[])
    if not isinstance(groups,list) or any(not isinstance(g,dict) or not isinstance(g.get('ids'),list) or len(g['ids'])!=2 or any(type(i) is not int for i in g['ids']) for g in groups):
        raise ValueError('Invalid joined label groups')
    continuations={g['ids'][1] for g in groups}
    for i,(before,after) in enumerate(zip(old['entries'],fresh['entries'])):
        if (before['id'],before['kind'],before['attribute'],newline(before['source'])) != (after['id'],after['kind'],after['attribute'],newline(after['source'])):
            raise ValueError('source content or node identity changed '+str(i))
        ru=before.get('ru')
        if not isinstance(ru,str) or (not ru.strip() and not (i in continuations and ru=='')) or JP.search(ru) and before.get('retainJapanese') is not True:
            raise ValueError('missing or unreviewed translation '+str(i))
        after['ru']=ru
        if before.get('retainJapanese') is True:after['retainJapanese']=True
    if 'additionalText' in old:
        # Unlike the explicitly reviewed legacy JP newline exception, these
        # additional labels require their exact source text on every rebase.
        additional_text_nodes(BeautifulSoup(path.read_bytes().decode('utf-8'),'html.parser'),old['additionalText'])
        fresh['additionalText']=[dict(entry) for entry in old['additionalText']]
    if 'additionalAttributes' in old:
        additional_attribute_nodes(BeautifulSoup(path.read_bytes().decode('utf-8'),'html.parser'),old['additionalAttributes'])
        fresh['additionalAttributes']=[dict(entry) for entry in old['additionalAttributes']]
    if 'joinedLabels' in old:
        fresh['joinedLabels']=[dict(g) for g in groups]
        joined_label_nodes(BeautifulSoup(path.read_bytes().decode('utf-8'),'html.parser'),fresh['entries'],fresh['joinedLabels'])
    return fresh

def apply(path,pack,out):
    raw=path.read_bytes()
    if pack['version']!=1 or pack['sha256']!=digest(raw):raise ValueError('source changed')
    soup=BeautifulSoup(raw.decode('utf-8'),'html.parser');before=structure(soup);ns=nodes(soup)
    additional=additional_text_nodes(soup,pack.get('additionalText',[]))
    attributes=additional_attribute_nodes(soup,pack.get('additionalAttributes',[]))
    entries=pack['entries']
    continuations=joined_label_nodes(soup,entries,pack.get('joinedLabels',[]))
    if len(ns)!=len(entries):raise ValueError('node count mismatch')
    for i,((k,t,a,v),e) in enumerate(zip(ns,entries)):
        ru=e.get('ru')
        if (e['id'],e['kind'],e['attribute'],e['source'])!=(i,k,a,v) or not isinstance(ru,str) or (not ru.strip() and not (i in continuations and ru=='')):raise ValueError('missing or mismatched translation '+str(i))
        # Japanese names deliberately retained require explicit reviewer flag.
        if JP.search(ru) and not e.get('retainJapanese'):raise ValueError('Japanese residue '+str(i))
        if k=='text':
            left=v[:len(v)-len(v.lstrip())];right=v[len(v.rstrip()):]
            t.replace_with(NavigableString(left+ru.strip()+right))
        else:t[a]=ru
    for t,v,ru in additional:
        left=v[:len(v)-len(v.lstrip())];right=v[len(v.rstrip()):]
        t.replace_with(NavigableString(left+ru.strip()+right))
    for t,attribute,ru in attributes:t[attribute]=ru
    if soup.html:soup.html['lang']='ru'
    credit=soup.find(attrs={'data-archive-credit':'true'})
    if credit and credit.string:credit.string=str(credit.string).replace('локальный исходник, не перевод.','русская редакция; требуется проверка перед публикацией.')
    assert structure(soup)==before,'DOM changed outside translation fields'
    if path.resolve()==out.resolve():raise ValueError('refusing to overwrite original')
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(str(soup),encoding='utf-8')
def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='mode',required=True)
    e=sub.add_parser('extract');e.add_argument('html',type=Path);e.add_argument('json',type=Path)
    a=sub.add_parser('apply');a.add_argument('html',type=Path);a.add_argument('json',type=Path);a.add_argument('output',type=Path)
    r=sub.add_parser('rebase');r.add_argument('old_json',type=Path);r.add_argument('html',type=Path);r.add_argument('output',type=Path);r.add_argument('--reviewed-double-cr',action='store_true')
    args=p.parse_args()
    if args.mode=='rebase':
        if args.output.exists():raise ValueError('use a new packet output')
        args.output.write_text(json.dumps(rebase_packet(json.loads(args.old_json.read_text(encoding='utf-8')),args.html,allow_double_cr=args.reviewed_double_cr),ensure_ascii=False,indent=2),encoding='utf-8')
    elif args.mode=='extract':args.json.write_text(json.dumps(packet(args.html),ensure_ascii=False,indent=2),encoding='utf-8')
    else:apply(args.html,json.loads(args.json.read_text(encoding='utf-8')),args.output)
if __name__=='__main__':main()
