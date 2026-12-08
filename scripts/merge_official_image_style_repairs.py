"""Merge only explicitly pinned visual repairs into an already validated image ZIP.

This never re-renders other assets or changes source identities, labels or masks.
Both bundles are checked by the existing original/pixel/provenance validator.
The output remains a private input to the normal encrypted reader build.
"""
import argparse
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from localized_official_images import load_image_bundle, create_image_bundle, sha


def referenced(value):
    if isinstance(value, dict):
        if 'file' in value and 'sha256' in value:
            yield value['file']
        for v in value.values():
            yield from referenced(v)
    elif isinstance(value, list):
        for v in value:
            yield from referenced(v)


def merge_records(base, repair, policy):
    if policy.get('version') != 1 or policy.get('status') != 'nine-local-repairs-byte-replayed':
        raise ValueError('Unreviewed style repair policy')
    if repair['sha256'] != policy['bundleSha256'] or repair['advertising'] is not None:
        raise ValueError('Unexpected style repair bundle')
    pins = {row['id']: row for row in policy['images']}
    revised = {row['id']: row for row in repair['images']}
    if len(pins) != len(policy['images']) or not pins or set(pins) != set(revised):
        raise ValueError('Unexpected style repair inventory')
    original = {row['id']: row for row in base['images']}
    if not set(pins) <= set(original):
        raise ValueError('Missing prior localized image')
    for ident, pin in pins.items():
        a, b = original[ident], revised[ident]
        if (a['original']['sha256'] != pin['originalSha256'] or
                a['localized']['sha256'] != pin['oldLocalizedSha256'] or
                b['localized']['sha256'] != pin['localizedSha256'] or
                b['generation']['image']['sha256'] != policy['generationSha256'] or
                b['allowedTextRectangles'] != pin['rectangles'] or
                b['generation']['pixelPreservation'].get('crop') != pin['generationCrop']):
            raise ValueError('Style repair hash or crop differs: ' + ident)
        if {k:v for k,v in a.items() if k not in ('localized','generation')} != {k:v for k,v in b.items() if k not in ('localized','generation')}:
            raise ValueError('Style repair changed source, mask or text: ' + ident)
    unchanged = [row for row in base['images'] if row['id'] not in pins]
    protected = set(referenced(unchanged)) | set(referenced(base['advertising']))
    manifest = copy.deepcopy(base['manifest'])
    manifest['images'] = [copy.deepcopy(revised.get(row['id'], row)) for row in base['images']]
    wanted = set(referenced(manifest))
    files = {}
    for name in sorted(wanted):
        old = base['files'].get(name)
        new = repair['files'].get(name)
        if name in protected and new is not None and old != new:
            raise ValueError('Style repair touches another image: ' + name)
        data = new if new is not None else old
        if data is None:
            raise ValueError('Missing style repair resource: ' + name)
        files[name] = data
    return manifest, files, protected


def merge(base_path, repair_path, policy_path, output):
    output = Path(output)
    if output.exists():
        raise ValueError('Use a new private style repair output')
    base, repair = load_image_bundle(base_path), load_image_bundle(repair_path)
    policy = json.loads(Path(policy_path).read_text(encoding='utf-8'))
    manifest, files, protected = merge_records(base, repair, policy)
    with TemporaryDirectory(prefix='private-style-repairs-') as td:
        root = Path(td)
        paths = {}
        for name, data in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            paths[name] = path
        result = create_image_bundle(manifest, paths, output)
    if any(base['files'][name] != result['files'][name] for name in protected):
        raise ValueError('Previously reviewed image resource changed')
    return {'version':1, 'status':'style-replacements-verified-not-published',
            'baseSha256':base['sha256'], 'repairSha256':repair['sha256'],
            'mergedSha256':result['sha256'], 'images':len(result['images']),
            'replacedImages':len(repair['images']),
            'unchangedImages':len(result['images'])-len(repair['images']),
            'protectedFiles':len(protected), 'outputBytes':output.stat().st_size}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base',type=Path)
    parser.add_argument('repair',type=Path)
    parser.add_argument('policy',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    print(json.dumps(merge(args.base,args.repair,args.policy,args.output),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
