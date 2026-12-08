"""Preserve a verified old page's stylesheet context beside the latest portal.

Only exact, unchanged legacy HTML can use this opt-in presentation. Sources and
the latest-by-URL selection remain untouched. CSS siblings change reference
tokens only; their complete dependencies must still have the exact old bytes.
The two private baselines are reproducible from the retained R50 inputs.
"""
import html
import json
import posixpath
import re
from html.parser import HTMLParser
from pathlib import Path
from zipfile import ZipFile

from bs4 import BeautifulSoup
from assemble_wayback import file_hash, member, MAX_RECORD
from static_official_header import header_variant
from import_common import raster_data_uri
from localized_official_images import (sha, _css_spans, _local_target, rewrite_css, ATTRIBUTE,
                                       LOCALIZED_KIND, json_bytes)

SCOPE = 'pandorasaga.com/'
KIND = 'retained-official-template-css'
BASELINES = {
    'f4b7373bb341faa7e38c7e0bf87f152154d9974ff38846baed7ca4f035f8c679': {'bytes': 279187410, 'variant': 'base'},
    '9efffac995160366e09ba434eb296114a679a702f1df2d83afb0e7dad5f07ab6': {'bytes': 282391572, 'variant': 'extended'},
    # Recovered extended R50: independent source/dependency proof; not ZIP-byte-identical.
    '491470794e6dcb5a60924efbc843e4ab05c84ee8a351f603ffdd16b2f0e44c24': {'bytes': 282391553, 'variant': 'extended'},
    # 08.12 offline replay: all 6443 official scope members match the previous
    # inventory digest; all 19 original CSS hashes and 101 dependency pairs verified.
    '7e4c72b47d68ae6a42a85f2756ec30b2d1b5ba9adc637a1d9df2d3a1f8ab3f4f': {'bytes': 282391552, 'variant': 'extended'},
}
# Chromium comparison established lost body/header backgrounds for these four
# retained early pages. Other early layouts do not acquire a guessed template.
REVIEWED_EARLY_CONTEXTS = {
    '305221350517d337460b9a5f822402d9255e7892d897310f07a8c7e79bc81492': ('http://pandorasaga.com/top/information_detail.action?id=114', '20080627171034'),
    'da1d4d8ca4daf685e1c3b21382d62a319f1dd6f0db9d4812080ab1855b22d90e': ('http://pandorasaga.com/top/information_detail.action?id=113', '20080212140049'),
    'c7bc1a8c13342d373278e9a06ba6a62faea5e8a2b87b6e67a17157859fd4d03d': ('http://pandorasaga.com/community/enquete_list.action', '20080328012253'),
    'c17aa04360ab99ea2fd3b214a820a30fd816bd9be1ead81a57dd8e20d212cb66': ('http://pandorasaga.com/top/information_detail.action?id=117', '20080218131515'),
}
MANIFEST = re.compile(r'raw_import/pandorasaga\.com--[0-9a-f]{8}/manifest\.json')
PAGE = re.compile(r'pages/[0-9a-f]{24}\.html')
ASSET = re.compile(r'assets/(?:[0-9a-f]{24}\.(?:css|png|gif|jpe?g|webp|ico|woff2?)|missing\.svg)')


def _scope(archive):
    names = [name for name in archive.namelist() if MANIFEST.fullmatch(name)]
    if len(names) != 1: raise ValueError('Retained styles require one official scope')
    name = names[0]; prefix = name.rsplit('/', 1)[0] + '/'
    manifest = json.loads(member(archive, name, MAX_RECORD))
    if manifest.get('scope') != SCOPE: raise ValueError('Wrong retained stylesheet scope')
    clean = json.loads(member(archive, prefix + 'clean/clean-manifest.json', MAX_RECORD))
    rows = {prefix + 'clean/' + row['path']: row for row in clean['files']}
    if len(rows) != len(clean['files']): raise ValueError('Duplicate retained stylesheet inventory')
    records = manifest['records']; by_path = {prefix + 'clean/' + r['clean']: r for r in records.values() if r.get('clean')}
    return {'prefix': prefix, 'records': records, 'byPath': by_path, 'rows': rows, 'cache': {}, 'sourceCache': {}}


def _read(archive, scope, path):
    if path in scope['cache']: return scope['cache'][path]
    data = member(archive, path, MAX_RECORD)
    row = scope['rows'].get(path)
    if path == scope['prefix'] + 'clean/assets/missing.svg':
        scope['cache'][path] = data; return data
    if not row or sha(data) != row['sha256']:
        raise ValueError('Retained stylesheet context has an invalid clean hash')
    scope['cache'][path] = data
    return data


def _identity(record):
    return {key: record.get(key) for key in ('requested', 'actual', 'timestamp', 'sha256')}


def _source(archive, scope, path):
    if path in scope['sourceCache']: return scope['sourceCache'][path]
    record = scope['byPath'].get(path)
    if not record: raise ValueError('Retained resource has no source record')
    raw = member(archive, scope['prefix'] + record['raw'], MAX_RECORD)
    if (record.get('status') != 'downloaded' or record.get('parseError')
            or sha(raw) != record['sha256'] or len(raw) != record['bytes']):
        raise ValueError('Retained resource raw source mismatch')
    result = {**_identity(record), 'format': record['format'], 'rawBytes': len(raw),
              'cleanPath': path, 'cleanSha256': sha(_read(archive, scope, path))}
    scope['sourceCache'][path] = result
    return result


def _links(data, path):
    result = []
    for tag in BeautifulSoup(data, 'html.parser').select('link[rel~=stylesheet]'):
        # A translated link title is not a stylesheet identity or condition.
        conditions = {key: value for key, value in tag.attrs.items() if key not in ('href', 'title')}
        value = tag.get('href', '')
        target = _local_target(value, path) if value else None
        if value and target is None: raise ValueError('Non-local retained stylesheet link')
        result.append({'path': target, 'conditions': conditions})
    return result


def _dependencies(data, path, prefix):
    result = set()
    for _, _, value in _css_spans(data.decode('utf-8')):
        value = value.strip()
        if not value or value.startswith('#') or raster_data_uri(value): continue
        target = _local_target(value, path)
        if not target or not target.startswith(prefix + 'clean/') or not ASSET.fullmatch(target.removeprefix(prefix + 'clean/')):
            raise ValueError('Retained CSS contains an unsafe dependency')
        result.add(target)
    return result


def _closure(archive, scope, roots):
    css = {}; resources = set(); pending = list(roots)
    while pending:
        path = pending.pop()
        if path in css: continue
        if not path.endswith('.css'): raise ValueError('A stylesheet link selected a non-CSS source')
        data = _read(archive, scope, path); css[path] = data
        for target in _dependencies(data, path, scope['prefix']):
            if target.endswith('.css'): pending.append(target)
            else: resources.add(target)
    return css, resources


def prepare(assembly, baseline, image_plan=None):
    """Reconstruct isolated prior CSS chains from an authenticated baseline."""
    if baseline is None: return None
    baseline = Path(baseline); digest = file_hash(baseline); pin = BASELINES.get(digest)
    if not pin or baseline.stat().st_size != pin['bytes']:
        raise ValueError('Unpinned official stylesheet baseline assembly')
    plan = {'baselineAssemblySha256': digest, 'baselineVariant': pin['variant'],
        'pages': {}, 'assets': {}, 'data': {}, 'dependencies': {}, 'localizedAssets': {}}
    current = _scope(assembly)
    with ZipFile(baseline) as previous:
        prior = _scope(previous)
        if current['prefix'] != prior['prefix']: raise ValueError('Retained stylesheet scope path differs')
        for url, record in current['records'].items():
            old_record = prior['records'].get(url, {})
            if (record.get('status') != 'downloaded' or record.get('parseError') or record.get('format') != 'html' or not PAGE.fullmatch(record.get('clean', ''))
                    or _identity(record) != _identity(old_record)): continue
            raw = member(assembly, current['prefix'] + record['raw'], MAX_RECORD)
            if sha(raw) != record['sha256']: raise ValueError('Retained page raw hash mismatch')
            variant = header_variant(raw, record, SCOPE)
            if variant not in ('2010', '2013'):
                if REVIEWED_EARLY_CONTEXTS.get(record['sha256']) != (record['requested'], record['timestamp']): continue
                variant = 'reviewed-early-context'
            path = current['prefix'] + 'clean/' + record['clean']
            old_path = prior['prefix'] + 'clean/' + old_record['clean']
            old_links = _links(_read(previous, prior, old_path), old_path)
            new_links = _links(_read(assembly, current, path), path)
            if [r['conditions'] for r in old_links] != [r['conditions'] for r in new_links]:
                raise ValueError('Unchanged raw page changed stylesheet order or media conditions')
            roots = [r['path'] for r in old_links if r['path']]
            if not roots: continue
            css, resources = _closure(previous, prior, roots)
            same = old_links == new_links and all(p in current['rows'] and _read(assembly, current, p) == data for p, data in css.items())
            # A newly available separate stylesheet needs its own review. It
            # cannot silently override an authenticated older context.
            if any(not old['path'] and new['path'] for old, new in zip(old_links, new_links)):
                raise ValueError('New stylesheet outside the retained page context requires review')
            dependency_sources = []
            for resource in sorted(resources):
                before = _read(previous, prior, resource)
                if resource not in assembly.namelist() or _read(assembly, current, resource) != before:
                    raise ValueError('Retained CSS dependency differs from the current original: ' + resource)
                if resource.endswith('/missing.svg'):
                    dependency_sources.append({'path': resource, 'sha256': sha(before), 'placeholder': True})
                else:
                    old_source = _source(previous, prior, resource); selected_source = _source(assembly, current, resource)
                    if (old_source['requested'], old_source['format']) != (selected_source['requested'], selected_source['format']):
                        raise ValueError('Retained CSS dependency changed URL identity')
                    dependency_sources.append({'path': resource, 'sha256': sha(before), 'bytes': len(before),
                        'priorSource': old_source, 'currentSource': selected_source, 'byteIdentityVerified': True})
            if same: continue
            dependency_by_path = {row['path']: row for row in dependency_sources}
            prefix = current['prefix'] + 'clean/'
            localization_sha = image_plan['bundleSha256'] if image_plan else None
            replacements = {p: prefix + 'assets/' + sha((KIND + ':' + digest + ':' + str(localization_sha) + ':' + p).encode())[:24] + '.css' for p in css}
            for resource in resources:
                target = (image_plan or {}).get('replacements', {}).get(resource)
                if target:
                    descriptor = image_plan['assets'][target]
                    if descriptor['kind'] != LOCALIZED_KIND: raise ValueError('Unexpected retained stylesheet image derivative')
                    replacements[resource] = target; plan['localizedAssets'][target] = descriptor
            for original_path, original in sorted(css.items()):
                target = replacements[original_path]
                text, used = rewrite_css(original.decode('utf-8'), original_path, replacements)
                output = text.encode('utf-8')
                bindings = [{'originalPath': a, 'selectedPath': b} for a, b in sorted(set(used))]
                asset = {'path': target, 'kind': KIND, 'format': 'CSS', 'sha256': sha(output), 'bytes': len(output),
                    'baselineAssemblySha256': digest, 'source': _source(previous, prior, original_path),
                    'originalCleanSha256': sha(original), 'referenceBindings': bindings,
                    'retainedDependencies': [dependency_by_path[p] for p in sorted(_dependencies(original, original_path, prior['prefix']) & resources)],
                    'stylesheetRulesChanged': False, 'imageLocalizationBundleSha256': localization_sha}
                if target in plan['assets'] and (plan['assets'][target] != asset or plan['data'][target] != output):
                    raise ValueError('Conflicting retained stylesheet derivative')
                plan['assets'][target] = asset; plan['data'][target] = output
                plan['dependencies'][target] = [row['selectedPath'] for row in bindings]
            bindings = [{'ordinal': i, 'currentPath': newer['path'], 'priorPath': older['path'], 'selectedPath': replacements[older['path']]}
                for i, (older, newer) in enumerate(zip(old_links, new_links)) if older['path']]
            assets = set(); localized = set(); pending = [row['selectedPath'] for row in bindings]
            while pending:
                target = pending.pop()
                if target in assets or target in localized: continue
                if target in plan['assets']:
                    assets.add(target); pending.extend(plan['dependencies'][target])
                elif target in plan['localizedAssets']: localized.add(target)
                else: raise ValueError('Incomplete retained stylesheet derivative closure')
            plan['pages'][path] = {'kind': 'retained-official-stylesheet-context', 'baselineAssemblySha256': digest,
                'sourcePage': _identity(record), 'legacyTemplate': variant, 'priorCleanPageSha256': sha(_read(previous, prior, old_path)),
                'currentCleanPageSha256': sha(_read(assembly, current, path)), 'stylesheetBindings': bindings,
                'stylesheetLinkCount': len(new_links),
                'assetPaths': sorted(assets), 'localizedAssetPaths': sorted(localized),
                'retainedDependencyCount': len(dependency_sources), 'retainedDependencyInventorySha256': sha(json_bytes(dependency_sources)),
                'htmlTextChanged': False, 'sourceCapturesChanged': False,
                'presentationPolicy': 'preserve-prior-reviewed-context-for-identical-source-html',
                'historicalPixelIdentityAtPageCaptureEstablished': False}
    return plan


class _StylesheetEdits(HTMLParser):
    def __init__(self, text, page_path, bindings, selected=False):
        super().__init__(convert_charrefs=False)
        self.text = text; self.page_path = page_path; self.bindings = {r['ordinal']: r for r in bindings}
        self.ordinal = 0; self.edits = []; self.seen = set(); self.selected = selected
        self.lines = [0] + [m.end() for m in re.finditer('\n', text)]

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag.lower() != 'link' or 'stylesheet' not in (values.get('rel') or '').lower().split(): return
        ordinal = self.ordinal; self.ordinal += 1
        binding = self.bindings.get(ordinal)
        if not binding: return
        expected = binding['selectedPath'] if self.selected else binding['currentPath']
        actual = _local_target(values.get('href') or '', self.page_path)
        if actual != expected: raise ValueError('Retained stylesheet HTML binding changed')
        self.seen.add(ordinal)
        if self.selected: return
        raw = self.get_starttag_text(); row, col = self.getpos(); offset = self.lines[row - 1] + col
        candidates = [m for m in ATTRIBUTE.finditer(raw, re.match(r'<\s*[^\s/>]+', raw).end()) if m['name'].lower() == 'href']
        if len(candidates) != 1: raise ValueError('Missing or duplicated stylesheet href')
        match = candidates[0]; group = next(k for k in ('double', 'single', 'bare') if match[k] is not None)
        replacement = posixpath.relpath(binding['selectedPath'], posixpath.dirname(self.page_path))
        self.edits.append((offset + match.start(group), offset + match.end(group), html.escape(replacement, quote=True)))

    def handle_startendtag(self, tag, attrs): self.handle_starttag(tag, attrs)


def rewrite_page(data, scope, page_path, plan):
    metadata = (plan or {}).get('pages', {}).get(page_path)
    if scope != SCOPE or not metadata: return data, None
    text = data.decode('utf-8'); parser = _StylesheetEdits(text, page_path, metadata['stylesheetBindings'])
    parser.feed(text); parser.close()
    if parser.seen != set(parser.bindings): raise ValueError('Incomplete retained stylesheet HTML bindings')
    for start, end, value in reversed(parser.edits): text = text[:start] + value + text[end:]
    return text.encode('utf-8'), metadata


def validate_page(data, page_path, metadata, plan):
    if not plan or metadata != plan['pages'].get(page_path): raise ValueError('Unverified retained stylesheet page provenance')
    parser = _StylesheetEdits(data.decode('utf-8'), page_path, metadata['stylesheetBindings'], selected=True)
    parser.feed(data.decode('utf-8')); parser.close()
    if parser.seen != set(parser.bindings) or parser.ordinal != metadata['stylesheetLinkCount']:
        raise ValueError('Incomplete or extra retained stylesheet page presentation')


def validate_asset(record, data, plan):
    path = record.get('path')
    if not plan or record != plan['assets'].get(path) or data != plan['data'].get(path):
        raise ValueError('Retained stylesheet differs from its authenticated replay')
