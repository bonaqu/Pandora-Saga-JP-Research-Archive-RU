"""Compose the verified section40, native7 and gold9 editorial image batches.

Private, offline only. A partial checkpoint is never a release-ready bundle.
No font, key or historical image is embedded in this script.
"""
import argparse
import copy
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import localized_official_images as L
import repair_official_section_typography as R
from merge_official_image_style_repairs import merge_records

BASE_SHA = '4b0c9624277b2c00d61f454bad34ccd01a287a538b24ae71a899aac73bbf1ece'
NATIVE_SHA = '622f76f8ec564976322ecaa2eda57c08d435133966a39b3d9046016757f50697'
PARTIAL_SHA = '65a58e7b6366d916949790eb268c15bcef4e581bcf5a4058c11700d3fe9054b3'


def load_pinned(path, expected):
    if L.sha(Path(path).read_bytes()) != expected:
        raise ValueError('Input bundle differs from its reviewed SHA-256')
    # The exact container hash binds the original ZIP; validate every member.
    return L.load_image_bundle(path)


def append_supplement(manifest, files, supplement):
    """Append disjoint source identities; never silently overwrite an asset."""
    if supplement['advertising'] is not None:
        raise ValueError('Supplement must not replace advertising')
    a, b = manifest['images'], supplement['images']
    for key in ('id', 'original-sha'):
        value = (lambda r: r['id']) if key == 'id' else (lambda r: r['original']['sha256'])
        if set(map(value, a)) & set(map(value, b)):
            raise ValueError('Supplement overlaps an existing image: ' + key)
    additions = {n: v for n, v in supplement['files'].items() if n != 'manifest.json'}
    if set(additions) & set(files):
        raise ValueError('Supplement resource collision')
    return {**copy.deepcopy(manifest), 'images': copy.deepcopy(a+b)}, {**files, **additions}


def prepare(base, native, font, *, gold=None, policy=None, partial=False):
    if partial != (gold is None) or (gold is None) != (policy is None):
        raise ValueError('Supply reviewed gold bundle/policy, or explicitly select partial checkpoint')
    rows = R.selected(base['images'])
    outputs = R.render(rows, base['files'], font)
    manifest = copy.deepcopy(base['manifest'])
    files = dict(base['files'])
    gold_ids = {row['id'] for row in gold['images']} if gold else set()
    if gold_ids & set(outputs):
        raise ValueError('Style repair groups overlap')
    unchanged = [i for i in base['images'] if i['id'] not in outputs and i['id'] not in gold_ids]
    protected = set(R.referenced(unchanged)) | set(R.referenced(base['advertising']))
    for i in manifest['images']:
        ident = i['id']
        if ident not in outputs:
            continue
        data = outputs[ident]
        loc = dict(i['localized'], file='localized/native-style-'+ident+'.png', bytes=len(data), sha256=L.sha(data))
        gen = dict(loc, file='generated/native-style-'+ident+'.png')
        if ident in R.BUTTONS:
            i['allowedTextRectangles'].append(R.BUTTON_RECT[:])
            i['translations'].append({'source':'more','sourceLanguage':'en','ru':'Ещё','rectangle':1})
        recipe = L.json_bytes({'version':1,'method':L.NATIVE_METHOD,'originalSha256':i['original']['sha256'],
            'localizedSha256':loc['sha256'],'rectangles':i['allowedTextRectangles'],'translations':i['translations'],
            'renderer':{'tool':'repair_official_section_typography.py','version':1,'fontSha256':R.FONT_SHA,'dependencies':R.VERSIONS}})
        prompt = {'file':'prompts/native-style-'+ident+'.json','bytes':len(recipe),'sha256':L.sha(recipe)}
        i['localized'] = loc
        i['generation'] = {'method':L.NATIVE_METHOD,'image':gen,'prompt':prompt,'promptStatus':'native-recipe'}
        for spec, raw in ((loc,data),(gen,data),(prompt,recipe)):
            if spec['file'] in files and files[spec['file']] != raw:
                raise ValueError('Repair resource collision')
            files[spec['file']] = raw
    manifest, files = append_supplement(manifest, files, native)
    if gold is not None:
        stage = {'images':manifest['images'],'advertising':manifest['advertising'],'manifest':manifest,'files':files}
        manifest, files, _ = merge_records(stage, gold, policy)
    wanted = set(R.referenced(manifest))
    if any(n not in wanted or files[n] != base['files'][n] for n in protected):
        raise ValueError('Unrelated image changed')
    if any(next(i for i in manifest['images'] if i['id']==old['id']) != old for old in unchanged + native['images']):
        raise ValueError('Unrelated manifest record changed')
    if any(files[n] != v for n,v in native['files'].items() if n != 'manifest.json'):
        raise ValueError('Native supplement bytes changed')
    final = {n:files[n] for n in wanted}
    final['manifest.json'] = L.json_bytes(manifest)
    checks = L.validate_manifest(manifest, final)
    if len(checks) != 117:
        raise ValueError('Unexpected composed image inventory')
    ids = set(outputs) | gold_ids | {i['id'] for i in native['images']}
    return final, {'images':len(checks),'newNativeImages':len(native['images']),'replacedSectionImages':len(outputs),
        'gold9Included':gold is not None,'replacedGoldImages':len(gold_ids),'unchangedBaseImages':len(unchanged),
        'protectedBaseFiles':len(protected),'verifiedProtectedPixels':sum(checks[i]['outsidePixels'] for i in ids),
        'outsideChangedPixels':sum(checks[i]['outsideChangedPixels'] for i in ids)}


def write_verified(files, path, expected=None):
    """Same canonical ZIP serialization as import_common; check every member."""
    path = Path(path)
    with ZipFile(path,'x',ZIP_DEFLATED,compresslevel=9) as z:
        for name in sorted(files):
            info=ZipInfo(name,date_time=(1980,1,1,0,0,0))
            info.create_system=3;info.external_attr=0o100600<<16;info.compress_type=ZIP_DEFLATED
            z.writestr(info,files[name],compresslevel=9)
    with ZipFile(path) as z:
        if z.namelist()!=sorted(files) or any(z.read(n)!=files[n] for n in files):
            raise ValueError('Canonical archive member verification failed')
    result=L.sha(path.read_bytes())
    if expected is not None and result!=expected:
        raise ValueError('Canonical archive differs from reviewed checkpoint')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('base','native','font','output'):
        p.add_argument(arg,type=Path)
    p.add_argument('--gold-repair',type=Path);p.add_argument('--gold-policy',type=Path)
    p.add_argument('--partial',action='store_true',help='Explicit incomplete checkpoint; excludes gold9')
    a=p.parse_args()
    if a.partial == bool(a.gold_repair) or bool(a.gold_repair)!=bool(a.gold_policy):
        p.error('Choose --partial, or both --gold-repair and --gold-policy')
    base,native=load_pinned(a.base,BASE_SHA),load_pinned(a.native,NATIVE_SHA)
    gold=L.load_image_bundle(a.gold_repair) if a.gold_repair else None
    policy=json.loads(a.gold_policy.read_text(encoding='utf-8')) if gold else None
    files, report=prepare(base,native,a.font,gold=gold,policy=policy,partial=a.partial)
    report.update(version=1,status='partial-checkpoint-not-published' if a.partial else 'composed-private-input-not-published',
        outputSha256=write_verified(files,a.output,PARTIAL_SHA if a.partial else None),outputBytes=a.output.stat().st_size,
        manifestSha256=L.sha(files['manifest.json']),members=len(files))
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
