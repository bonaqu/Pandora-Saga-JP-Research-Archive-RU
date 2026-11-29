from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit, unquote
import json
root=Path('dist').resolve()
class Links(HTMLParser):
    def __init__(self): super().__init__(); self.links=[]
    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if k in ('href','src') and v: self.links.append(v)
for p in root.rglob('*.html'):
    parser=Links(); parser.feed(p.read_text(encoding='utf-8'))
    for link in parser.links:
        u=urlsplit(link)
        if u.scheme or not u.path: continue
        target=(p.parent/unquote(u.path)).resolve()
        assert target.is_relative_to(root) and target.is_file(),(p,link)
rows=json.loads((root/'sources.json').read_text())
assert len(rows)==len(list((root/'pages').glob('*.html')))
assert len({r['id'] for r in rows})==len(rows)
print('All internal links and source IDs checked:',len(rows))
