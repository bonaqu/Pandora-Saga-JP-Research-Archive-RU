"""Bind the actual public reader and all released editions to a release manifest.

Private plaintext ZIPs, source captures and keys are never inputs; the cloud loader and ciphertext manifest are public integrity inputs.
"""
import hashlib
import json
import re
from pathlib import PurePosixPath

BASE_FILES = frozenset(('index.html','library.html','private-review.html',
                        'classic.html','portal.html','portal-cloud.js','portal-reader.js','official-release/manifest.json',
                        'private-review.js','reader-cloud.js','reader-release/manifest.json','style.css','nav.js','localization-index.json',
                        'archive-catalog.html','archive-catalog.json','archive-catalog.js','archive-news.html','archive-news-oldest.html'))
ASSETS = frozenset(('.css','.png','.jpg','.jpeg','.gif','.webp','.avif',
                    '.woff','.woff2','.mp4','.webm','.ogg'))

def digest(data):
    return hashlib.sha256(data).hexdigest()

def content_path(name, suffixes):
    if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*',name):
        raise ValueError('Unsafe public content path')
    path=PurePosixPath(name)
    if any(p in ('.','..') for p in name.split('/')) or path.suffix.lower() not in suffixes:
        raise ValueError('Unsafe public content type or path')
    return 'local-content/'+name

def expected_paths(index):
    if index.get('version')!=1 or not isinstance(index.get('pages'),list):
        raise ValueError('Invalid localization index')
    paths=set(BASE_FILES)
    ids=set()
    contents=set()
    for entry in index['pages']:
        rid=entry['sourceId']
        if not isinstance(rid,str) or not re.fullmatch(r'[0-9]+',rid) or rid in ids:
            raise ValueError('Duplicate or invalid public source ID')
        ids.add(rid)
        if entry['review']!='full-ru-reviewed' or entry['translationMethod']!='editorial':
            raise ValueError('Unexpected public edition status')
        content=content_path(entry['file'],{'.html'})
        if content in contents:
            raise ValueError('Duplicate public HTML path')
        contents.add(content)
        paths.update(('localized/'+rid+'.html',content))
        assets=entry.get('assets',[])
        if not isinstance(assets,list):
            raise ValueError('Invalid public asset list')
        paths.update(content_path(a,ASSETS) for a in assets)
    return sorted(paths)

def build_manifest(read,commit):
    index=json.loads(read('localization-index.json'))
    files=[]
    for path in expected_paths(index):
        data=read(path)
        files.append({'path':path,'bytes':len(data),'sha256':digest(data)})
    manifest={'version':1,'commit':commit,'localizedPages':len(index['pages']),'files':files}
    return (json.dumps(manifest,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode('utf-8')

def verify_publication(read,release):
    manifest_bytes=read('publication-manifest.json')
    if digest(manifest_bytes)!=release.get('publicationManifestSha256'):
        raise ValueError('Public publication manifest SHA-256 mismatch')
    manifest=json.loads(manifest_bytes)
    index_bytes=read('localization-index.json')
    index=json.loads(index_bytes)
    if manifest.get('version')!=1 or manifest.get('commit')!=release.get('commit'):
        raise ValueError('Public manifest release mismatch')
    if not (manifest.get('localizedPages')==release.get('localizedPages')==len(index['pages'])):
        raise ValueError('Public localization count mismatch')
    files=manifest.get('files')
    paths=expected_paths(index)
    if not isinstance(files,list) or [f.get('path') for f in files]!=paths:
        raise ValueError('Public manifest inventory mismatch')
    for f in files:
        path=f['path']
        data=index_bytes if path=='localization-index.json' else read(path)
        if len(data)!=f['bytes'] or digest(data)!=f['sha256']:
            raise ValueError('Public file SHA-256 or length mismatch: '+path)
    return manifest
