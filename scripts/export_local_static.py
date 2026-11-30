"""Export encrypted local static supplements separately from cloud runs.
Restore only in a private environment using the pinned recipient key.
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_STORED
from seal_wayback import PIN, ALGORITHM, fingerprint, unseal

SHA = re.compile(r'[0-9a-f]{64}')
COMMIT = re.compile(r'[0-9a-f]{40}')
PATH = re.compile(r'local-static/source-([0-9a-f]{64})/(manifest\.json|package\.cms\.part\d{4})')
OID = bytes.fromhex('060b2a864886f70d0109100117')
CHUNK = 256 * 1024
MAX_TOTAL = 256 * 1024 * 1024
MAX_MANIFEST = 1024 * 1024
FIELDS = {'version', 'storage', 'sourceSha256', 'packageName', 'algorithm', 'recipientSha256', 'ciphertextSha256', 'ciphertextBytes', 'zipSha256', 'parts'}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate(source, files, read, write):
    if not SHA.fullmatch(source) or 'manifest.json' not in files:
        raise ValueError('Missing local static manifest')
    raw = read('manifest.json', MAX_MANIFEST)
    m = json.loads(raw)
    if (set(m) != FIELDS or m['version'] != 1 or m['storage'] != 'authenticated-encrypted-local-static'
            or m['sourceSha256'] != source or m['packageName'] != f'local-static-{source}.zip'
            or m['algorithm'] != ALGORITHM or m['recipientSha256'] != PIN
            or any(not isinstance(m[k], str) or not SHA.fullmatch(m[k]) for k in ('ciphertextSha256', 'zipSha256'))
            or type(m['ciphertextBytes']) is not int or not 1 <= m['ciphertextBytes'] <= MAX_TOTAL):
        raise ValueError('Invalid local static manifest')
    parts = m['parts']
    if not isinstance(parts, list) or not 1 <= len(parts) <= MAX_TOTAL // CHUNK:
        raise ValueError('Invalid part count')
    names = {'manifest.json'}
    joined = hashlib.sha256()
    size = 0
    write('manifest.json', raw)
    for i, rec in enumerate(parts):
        name = f'package.cms.part{i:04d}'
        if (set(rec) != {'file', 'bytes', 'sha256'} or rec['file'] != name or name not in files
                or type(rec['bytes']) is not int or not 1 <= rec['bytes'] <= CHUNK
                or (i < len(parts) - 1 and rec['bytes'] != CHUNK)):
            raise ValueError('Invalid local static part metadata')
        data = read(name, CHUNK)
        if len(data) != rec['bytes'] or digest(data) != rec['sha256']:
            raise ValueError('Damaged encrypted part')
        if i == 0 and (not data.startswith(b'\x30') or OID not in data[:32]):
            raise ValueError('Not a CMS authenticated envelope')
        names.add(name)
        joined.update(data)
        size += len(data)
        write(name, data)
    if names != set(files) or size != m['ciphertextBytes'] or joined.hexdigest() != m['ciphertextSha256']:
        raise ValueError('Local static inventory or ciphertext mismatch')
    return {k: m[k] for k in ('sourceSha256', 'packageName', 'ciphertextBytes', 'ciphertextSha256', 'zipSha256')} | {'parts': len(parts)}


def check_expected(rows, expected):
    if expected is None:
        return
    matches = [r for r in rows if r['sourceSha256'] == expected['sourceSha256']]
    if (len(matches) != 1 or matches[0]['zipSha256'] != expected['supplementSha256']
            or ('ciphertextSha256' in expected and matches[0]['ciphertextSha256'] != expected['ciphertextSha256'])
            or ('ciphertextBytes' in expected and matches[0]['ciphertextBytes'] != expected['ciphertextBytes'])
            or ('encryptedParts' in expected and matches[0]['parts'] != expected['encryptedParts'])):
        raise ValueError('Expected retained local supplement missing or mismatched')


def export(repo, ref, output, expected=None):
    if output.exists():
        raise ValueError('Use a new archive output')
    def git(*args):
        return subprocess.check_output(['git', '-C', str(repo), *args])
    commit = git('rev-parse', '--verify', ref + '^{commit}').decode().strip()
    if not COMMIT.fullmatch(commit):
        raise ValueError('Invalid checkpoint')
    groups = {}
    for entry in git('ls-tree', '-r', '-z', '--full-tree', commit, '--', 'local-static').split(b'\0'):
        if not entry:
            continue
        header, path = entry.decode().split('\t', 1)
        mode, kind, blob = header.split()
        match = PATH.fullmatch(path)
        if not match or mode != '100644' or kind != 'blob' or not COMMIT.fullmatch(blob):
            raise ValueError('Unexpected local static tree entry')
        source, name = match.groups()
        groups.setdefault(source, {})[name] = blob
    if not groups:
        raise ValueError('No retained local static supplements')
    total = 0
    rows = []
    with TemporaryDirectory(dir=output.parent) as td:
        tmp = Path(td) / 'export.zip'
        with ZipFile(tmp, 'x', ZIP_STORED) as z:
            for source, files in sorted(groups.items()):
                def read(name, limit):
                    nonlocal total
                    size = int(git('cat-file', '-s', files[name]))
                    if not 1 <= size <= limit or total + size > MAX_TOTAL:
                        raise ValueError('Local static export size limit')
                    data = git('cat-file', 'blob', files[name])
                    if len(data) != size:
                        raise ValueError('Blob size mismatch')
                    total += size
                    return data
                rows.append(validate(source, files, read, lambda name, data: z.writestr(f'local-static/source-{source}/{name}', data)))
            check_expected(rows, expected)
            index = {'version': 1, 'status': 'encrypted-local-static-only', 'checkpointCommit': commit, 'bundles': rows}
            z.writestr('index.json', json.dumps(index, indent=2) + '\n')
        with output.open('xb') as dest, tmp.open('rb') as src:
            shutil.copyfileobj(src, dest)
    return index


def restore(archive, cert, secret, output):
    if output.exists() or fingerprint(cert) != PIN:
        raise ValueError('Use a new private destination and pinned recipient')
    with TemporaryDirectory(dir=output.parent) as td, ZipFile(archive) as outer:
        stage = Path(td)
        inner = archive
        if outer.namelist() == ['local-static-recovery.zip']:
            info = outer.getinfo('local-static-recovery.zip')
            if not 1 <= info.file_size <= MAX_TOTAL + 2 * MAX_MANIFEST:
                raise ValueError('Wrapped export size limit')
            inner = stage / 'inner.zip'
            with outer.open(info) as src, inner.open('xb') as dest:
                shutil.copyfileobj(src, dest)
        clear = stage / 'clear'
        clear.mkdir()
        with ZipFile(inner) as z:
            infos = z.infolist()
            if len({i.filename for i in infos}) != len(infos) or sum(i.file_size for i in infos) > MAX_TOTAL + MAX_MANIFEST:
                raise ValueError('Unsafe local static inventory')
            groups = {}
            for info in infos:
                if info.filename == 'index.json':
                    continue
                match = PATH.fullmatch(info.filename)
                if not match:
                    raise ValueError('Unexpected export member')
                source, name = match.groups()
                groups.setdefault(source, set()).add(name)
            def read_path(path, maximum):
                info = z.getinfo(path)
                if not 1 <= info.file_size <= maximum:
                    raise ValueError('Member size limit')
                return z.read(info)
            index = json.loads(read_path('index.json', MAX_MANIFEST))
            if (set(index) != {'version', 'status', 'checkpointCommit', 'bundles'} or index['version'] != 1
                    or index['status'] != 'encrypted-local-static-only' or not COMMIT.fullmatch(index['checkpointCommit'])):
                raise ValueError('Invalid export index')
            rows = index['bundles']
            if not rows or len(rows) != len(groups) or {r['sourceSha256'] for r in rows} != set(groups):
                raise ValueError('Index inventory mismatch')
            from build_private_review import verify_assembly_input
            for row in rows:
                source = row['sourceSha256']
                folder = stage / ('source-' + source)
                folder.mkdir()
                checked = validate(source, groups[source], lambda name, limit: read_path(f'local-static/source-{source}/{name}', limit), lambda name, data: (folder / name).write_bytes(data))
                if checked != row:
                    raise ValueError('Index hash mismatch')
                unseal(folder, cert, secret, clear / row['packageName'])
                verify_assembly_input(clear, {'file': row['packageName'], 'sha256': row['zipSha256']})
        if output.exists():
            raise ValueError('Destination appeared')
        clear.rename(output)
    return index


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='mode', required=True)
    e = sub.add_parser('export')
    e.add_argument('--repo', type=Path, default=Path('.'))
    e.add_argument('--ref', required=True)
    e.add_argument('--output', type=Path, required=True)
    e.add_argument('--expected', type=Path)
    r = sub.add_parser('restore')
    for name in ('archive', 'cert', 'secret', 'output'):
        r.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    if a.mode == 'export':
        index = export(a.repo, a.ref, a.output, json.loads(a.expected.read_text())['localStaticPilot'] if a.expected else None)
    else:
        index = restore(a.archive, a.cert, a.secret, a.output)
    print(index['status'], len(index['bundles']), 'supplements')


if __name__ == '__main__':
    main()
