"""Suggest exact-node Russian reuse from authenticated private editorial packets.

This is a private review aid, not a translator: no automatic application,
network, publication or inferred mappings. Even unanimous suggestions need
review in context. Original nodes and the input review hash remain attached.
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from assemble_wayback import file_hash, member, MAX_RECORD
from audit_private_browser import inventory
from build_private_review import verified_packets, sha
from dom_translation import packet
from import_common import JP


def identity(entry):
    # apply() preserves the target's outer whitespace separately. Do not
    # normalize any inner whitespace, punctuation, characters or case.
    return (entry['kind'], entry['attribute'], entry['source'].strip())


def candidate_index(packets):
    index = defaultdict(lambda: defaultdict(set))
    for pid, versions in packets.items():
        for p, bound, label in versions:
            if not bound:
                continue  # no unbound legacy or external translations
            for e in p['entries']:
                ru = e.get('ru')
                flag = e.get('retainJapanese') is True
                if not isinstance(ru,str) or not ru.strip() or (JP.search(ru) and not flag):
                    raise ValueError('Unreviewed authenticated translation entry')
                # Preserve a deliberate retained-Japanese flag as part of the
                # variant identity. No silent choice between disagreements.
                index[identity(e)][(ru.strip(),flag)].add((pid,label))
    return index


def suggest(pack, index):
    rows = []
    counts = dict(nodes=len(pack['entries']), unanimous=0, conflicting=0, unmatched=0)
    for e in pack['entries']:
        row = dict(e)
        row['ru'] = None
        options = index.get(identity(e),{})
        if len(options)==1:
            (ru,flag),sources = next(iter(options.items()))
            row['candidate']={'ru':ru,'retainJapanese':flag,'sources':[{'id':i,'bundle':b} for i,b in sorted(sources)]}
            row['suggestionStatus']='unanimous-review-required'
            counts['unanimous']+=1
        elif options:
            row['suggestionStatus']='conflict-review-required'
            row['candidateVariants']=[{'ru':ru,'retainJapanese':flag,'sources':[{'id':i,'bundle':b} for i,b in sorted(sources)]} for (ru,flag),sources in sorted(options.items())]
            counts['conflicting']+=1
        else:
            row['suggestionStatus']='no-exact-match'
            counts['unmatched']+=1
        rows.append(row)
    return {'version':1,'sha256':pack['sha256'],'entries':rows,'counts':counts}


def build(review, source_dir, export, cert, secret):
    with TemporaryDirectory(prefix='private-editorial-reuse-') as td:
        stage=Path(td)
        packets,bundles=verified_packets(export,source_dir,cert,secret,stage)
        index=candidate_index(packets)
        result=[]
        with ZipFile(review) as z:
            inventory(z)
            report=json.loads(member(z,'review-manifest.json',MAX_RECORD))
            if report['bundles']!=bundles:
                raise ValueError('Review and authenticated bundle inventory differ')
            for row in report['pages']:
                if row['status']=='translated':
                    continue
                if row['status'] not in ('no-compatible-edition','conflicting-compatible-editions'):
                    raise ValueError('Unknown pending review status')
                raw=member(z,row['path'],MAX_RECORD)
                if sha(raw)!=row['sourceSha256'] or sha(raw)!=row['outputSha256']:
                    raise ValueError('Pending page does not match unedited source')
                temp=stage/'pending.html';temp.write_bytes(raw)
                p=packet(temp)
                if len(p['entries'])!=row['sourceNodes']:
                    raise ValueError('Pending node count changed')
                result.append({'id':Path(row['path']).stem,'path':row['path'],'url':row['url'],'capture':row['capture'],'sourceLimit':row.get('sourceLimit'),'packet':suggest(p,index)})
    totals={k:sum(r['packet']['counts'][k] for r in result) for k in ('nodes','unanimous','conflicting','unmatched')}
    return {'version':1,'status':'private-suggestions-only','reviewSha256':file_hash(review),'authenticatedBundles':len(bundles),'pages':result,'totals':totals}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('review','source-dir','export','cert','secret','output'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():
        p.error('Use a new private report output')
    report=build(a.review,a.source_dir,a.export,a.cert,a.secret)
    # Only the private file gets source texts and suggestions. Stdout has
    # aggregate counts, never keys, plaintext pages or candidate strings.
    with a.output.open('x',encoding='utf-8') as f:
        json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k!='pages'}|{'pageCount':len(report['pages'])}))

if __name__=='__main__':
    main()
