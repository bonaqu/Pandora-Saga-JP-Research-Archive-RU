"""Extract only public navigation metadata from a verified local review ZIP."""
import argparse,hashlib,json,re,zipfile
from pathlib import Path
from bs4 import BeautifulSoup
from archive_catalog import validate_catalog,official_route
from publish_reader_release import LIMIT,UNCOMPRESSED_LIMIT

PAGE=re.compile(r'raw_import/[A-Za-z0-9._-]+/clean/pages/[a-f0-9]{24}\.html')
def digest(data):
    return hashlib.sha256(data).hexdigest()

def extract(review_path,assembly):
    p=Path(review_path)
    if p.stat().st_size>LIMIT:
        raise ValueError('Review ZIP too large')
    raw=p.read_bytes()
    sha=digest(raw)
    baseline=assembly['privateReview']['navigation']['archiveSha256']
    pilot=assembly.get('localStaticPilot',{})
    valid={baseline}
    if pilot.get('baseReviewSha256')==baseline:
        valid.add(pilot.get('reviewSha256'))
    if sha not in valid:
        raise ValueError('Review ZIP does not match current assembly')
    with zipfile.ZipFile(p) as z:
        infos=z.infolist()
        names=[i.filename for i in infos]
        if len(set(names))!=len(names) or len(names)>10000 or sum(i.file_size for i in infos)>UNCOMPRESSED_LIMIT or any(i.file_size>16*1024*1024 for i in infos):
            raise ValueError('Invalid review inventory')
        m=json.loads(z.read('review-manifest.json'))
        if m['version']!=1 or m['status']!='private-review-only':
            raise ValueError('Expected private review ZIP')
        rows=[]
        paths=set()
        for row in m['pages']:
            path=row['path']
            if not PAGE.fullmatch(path) or path in paths:
                raise ValueError('Invalid page path')
            paths.add(path)
            body=z.read(path)
            if digest(body)!=row['outputSha256']:
                raise ValueError('Page SHA-256 mismatch')
            title=' '.join(row['title'].split())
            if not title:
                h=BeautifulSoup(body,'html.parser').find(['h1','h2'])
                title=' '.join(h.get_text(' ',strip=True).split()) if h else ''
            rows.append({'id':Path(path).stem,'title':(title or row['url'] or row['scope'])[:240],
                         'scope':row['scope'],'capture':row['capture'],'status':row['status'],
                         'limited':bool(row.get('sourceLimit')),'placeholders':row['visual']['placeholderImages'],
                         'officialRoute':official_route(row['url'],row['scope'],bool(row.get('sourceLimit')))})
        if paths!={n for n in names if PAGE.fullmatch(n)}:
            raise ValueError('Review page inventory mismatch')
    data={'version':2,'status':'local-archive-catalog-only','reviewSha256':sha,'pages':rows}
    if not validate_catalog(data,assembly)[0]:
        raise ValueError('Catalog is not current')
    return data

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--review',required=True,type=Path)
    parser.add_argument('--assembly-progress',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    data=extract(args.review,json.loads(args.assembly_progress.read_text(encoding='utf-8')))
    args.output.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Catalog:',len(data['pages']),'metadata-only rows')
if __name__=='__main__':
    main()
