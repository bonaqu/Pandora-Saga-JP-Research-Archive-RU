"""Verify the independently pinned R50 style context against a reconstructed R53.
Private offline inputs only. Run with the documented CPython/BeautifulSoup versions.
Never execute archival scripts or decrypt editorial packages in this check.
"""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile
from assemble_wayback import file_hash
from build_private_review import verify_assembly_input, fragment_info, visual_refs
from localized_official_images import sha, load_image_bundle, prepare_image_derivatives, LOCALIZED_KIND
import retained_official_styles as styles

SCOPE_PREFIX = 'raw_import/pandorasaga.com--3a38b18f/'
BASE_SHA = '7e4c72b47d68ae6a42a85f2756ec30b2d1b5ba9adc637a1d9df2d3a1f8ab3f4f'
ASSEMBLY_SHA = 'aaeb77a7ca3be2568a259dff22b8ca6572b8b6ddddff106a751f6299b12779ee'
INVENTORY_SHA = 'dc4f1e25c35b1fda20dddeecf97c6c235beaabc957239678c33885c4e418e182'
IMAGES_SHA = '33726d2a2149073bb9209ab88b9f327f6d011653a212e892245f410ce132a2a6'


def verify(baseline, assembly, source_dir, image_bundle):
    if file_hash(baseline)!=BASE_SHA or file_hash(assembly)!=ASSEMBLY_SHA or file_hash(image_bundle)!=IMAGES_SHA:
        raise ValueError('Inputs differ from reviewed checkpoints')
    with ZipFile(baseline) as z:
        if z.testzip() is not None:raise ValueError('Baseline CRC failed')
        records=[{'path':n,'sha256':sha(z.read(n)),'bytes':z.getinfo(n).file_size}
                 for n in sorted(z.namelist()) if n.startswith(SCOPE_PREFIX)]
        inventory=sha((json.dumps(records,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode())
        if len(records)!=6443 or inventory!=INVENTORY_SHA:raise ValueError('Official scope inventory differs')
        ar=json.loads(z.read('raw_import/assembly-report.json'))
        if len(ar['inputs'])!=75:raise ValueError('Unexpected baseline inputs')
        for row in ar['inputs']:verify_assembly_input(source_dir,row)
    with ZipFile(assembly) as z:
        if z.testzip() is not None:raise ValueError('Assembly CRC failed')
        ar=json.loads(z.read('raw_import/assembly-report.json'))
        if len(ar['inputs'])!=78 or ar['cleanedHtml']!=463:raise ValueError('Unexpected assembly inventory')
        for row in ar['inputs']:verify_assembly_input(source_dir,row)
        image_plan=prepare_image_derivatives(z,load_image_bundle(image_bundle))
        plan=styles.prepare(z,baseline,image_plan)
        dependencies=set()
        for asset in plan['assets'].values():
            styles.validate_asset(asset,plan['data'][asset['path']],plan)
            dependencies.update((d['path'],d['sha256']) for d in asset['retainedDependencies'])
        assets=set(z.namelist())|set(plan['assets'])|set(image_plan['assets'])
        refs=0
        for path in plan['pages']:
            before=z.read(path);after,metadata=styles.rewrite_page(before,'pandorasaga.com/',path,plan)
            styles.validate_page(after,path,metadata,plan)
            if fragment_info(before,path)!=fragment_info(after,path):raise ValueError('Fragment navigation changed')
            targets,_=visual_refs(after,path)
            if set(targets)-assets:raise ValueError('Missing retained local asset')
            refs+=len(targets)
        count=sum(a['kind']==LOCALIZED_KIND for a in image_plan['assets'].values())
        result={'status':'offline-style-preflight-only','officialScopeMembers':len(records),'officialScopeInventorySha256':inventory,
                'pages':len(plan['pages']),'css':len(plan['assets']),'dependencies':len(dependencies),
                'localizedDependencies':len(plan['localizedAssets']),'imageDerivatives':count,
                'imageCssDerivatives':len(image_plan['assets'])-count,'localReferencesChecked':refs}
        if (result['pages'],result['css'],result['dependencies'],result['localizedDependencies'],count,result['imageCssDerivatives'],refs)!=(179,19,101,4,117,6,5470):
            raise ValueError('Unexpected style replay counts')
        return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('baseline','assembly','source_dir','image_bundle'):p.add_argument(name,type=Path)
    a=p.parse_args()
    print(json.dumps(verify(a.baseline,a.assembly,a.source_dir,a.image_bundle),ensure_ascii=False,indent=2))
