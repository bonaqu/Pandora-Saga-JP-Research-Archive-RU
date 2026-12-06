#!/usr/bin/env python3
"""Publish the two fixed, explicitly approved R48 ciphertext commits. No private key."""
import hashlib
import json
import os
import re
import stat
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

REPOSITORY = 'bonaqu/Pandora-Saga-JP-Research-Archive-RU'
UPLOAD_REF = 'refs/heads/work/r48-approved-upload'
RAW_REF = 'refs/heads/raw-wayback-dump'
CANDIDATE_REF = 'refs/heads/work/r48-approved-release'
RAW_BASE = '457c2db0303d235168499efb8550956691d54ec8'
RAW_FINAL = '5ec19b5afa808e8f8f94b7dcad187f29dccf072e'
RAW_TREE = '415186122e14ada2215167fe53738dcd91b0ce4f'
CODE_BASE = '53ee914ed15d0669ebfbcb4b31e0907b2c7211b0'
CODE_FINAL = '4fa2f3f61884448722e955045e9b7336cbb5d233'
CODE_TREE = '5af6253465265af044320fc50c393091c7878f47'
BUNDLE_SHA = '4090508d53fa602a9d2c550484323e4db52c98973757bb87cd73db2149a7ab63'
BUNDLE_BYTES = 342639410
MANIFEST_SHA = '985cb3b9dd67fd8963673cb3130a104bb6cde8cd54873eaab11483435b164b2a'
INVENTORY_SHA = '9a7b99b3df6da16a32b0cc51d52dea25c5e90591a8d250ca665d7efd473d8df5'
CHUNK_BYTES = 4 * 1024 * 1024
BASES = (RAW_BASE, CODE_BASE)
HEADS = {RAW_FINAL: 'refs/heads/work/r48-retention-final', CODE_FINAL: 'refs/heads/work/r48-private-final'}
META_FILES = {'archive-catalog.json', 'assembly-progress.json', 'editorial-progress.json',
              'fan-navigation-priorities.json', 'fan-visual-priorities.json',
              'official-navigation-priorities.json', 'official-visual-priorities.json'}
RAW_PATH = re.compile(r'(?:direct-sources/source-[0-9a-f]{64}/(?:manifest\.json|package\.cms\.part[0-9]{4})|editorial/[a-zA-Z0-9_-]+/(?:manifest\.json|editorial-packets\.cms))')
READER_PATH = re.compile(r'data/reader-release/(?:manifest\.json|part-[0-9]{3}\.bin)')
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def require(value, message):
    if not value:
        raise RuntimeError(message)


def git(*args, check=True):
    result = subprocess.run(['git', '-C', str(ROOT), *args], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, check=False)
    if check and result.returncode:
        raise RuntimeError('Git operation failed: ' + result.stderr.decode(errors='replace')[-4000:])
    return result


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verified_json(path, expected, limit):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= limit, 'Unsafe JSON input')
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, 'Approved JSON hash differs: ' + path.name)
    return json.loads(data)


def remote_heads():
    output = git('ls-remote', '--heads', 'origin', RAW_REF, CANDIDATE_REF).stdout.decode()
    found = {}
    for line in output.splitlines():
        object_id, name = line.split('\t', 1)
        require(name in (RAW_REF, CANDIDATE_REF) and name not in found and re.fullmatch(r'[0-9a-f]{40}', object_id),
                'Unexpected remote ref response')
        found[name] = object_id
    require(found.get(RAW_REF) in (RAW_BASE, RAW_FINAL), 'Raw branch moved outside the approved transition')
    require(found.get(CANDIDATE_REF) in (None, CODE_FINAL), 'Candidate branch has an unexpected head')
    return found


def verify_context():
    require(os.environ.get('GITHUB_REPOSITORY') == REPOSITORY, 'Unexpected repository')
    require(os.environ.get('GITHUB_EVENT_NAME') == 'push' and os.environ.get('GITHUB_REF') == UPLOAD_REF,
            'Only the approved upload-branch push may run this publisher')
    require(os.environ.get('GITHUB_SERVER_URL') == 'https://github.com', 'Unexpected GitHub server')
    require(Path(os.environ['GITHUB_WORKSPACE']).resolve() == ROOT, 'Unexpected checkout directory')
    require(git('rev-parse', 'HEAD').stdout.decode().strip() == os.environ.get('GITHUB_SHA'), 'Checkout commit differs from push event')
    require(not git('status', '--porcelain', '--untracked-files=all').stdout, 'Checkout must be clean')
    origin = urlsplit(git('remote', 'get-url', 'origin').stdout.decode().strip())
    require(origin.scheme == 'https' and origin.hostname == 'github.com' and not origin.username and not origin.password and
            origin.path.strip('/') in (REPOSITORY, REPOSITORY + '.git') and not origin.query and not origin.fragment,
            'Origin is not the fixed approved repository')


def reconstruct_bundle(manifest, destination):
    require(manifest['version'] == 1 and manifest['kind'] == 'approved-r48-ciphertext-git-bundle', 'Unexpected bundle format')
    require(manifest['bundleSha256'] == BUNDLE_SHA and manifest['bundleBytes'] == BUNDLE_BYTES and
            manifest['chunkBytes'] == CHUNK_BYTES and len(manifest['parts']) == 82, 'Unexpected bundle scope')
    for key, expected in (('rawBase', RAW_BASE), ('rawFinal', RAW_FINAL), ('rawTree', RAW_TREE),
                          ('codeBase', CODE_BASE), ('codeFinal', CODE_FINAL), ('codeTree', CODE_TREE)):
        require(manifest[key] == expected, 'Manifest Git binding differs')
    expected_names = {f'chunk-{index:03d}.bin' for index in range(82)}
    require({path.name for path in (HERE / 'chunks').iterdir()} == expected_names, 'Unexpected chunk-directory contents')
    total, whole = 0, hashlib.sha256()
    with destination.open('xb') as out:
        for index, row in enumerate(manifest['parts']):
            name = f'chunk-{index:03d}.bin'
            require(row['file'] == name and row['path'] == 'release_upload/r48/chunks/' + name, 'Unexpected chunk path/order')
            expected_size = min(CHUNK_BYTES, BUNDLE_BYTES - total)
            path = HERE / 'chunks' / name
            require(path.is_file() and not path.is_symlink() and row['bytes'] == path.stat().st_size == expected_size,
                    'Chunk size or type differs')
            data = path.read_bytes()
            require(hashlib.sha256(data).hexdigest() == row['sha256'] and
                    hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest() == row['gitBlobSha'],
                    'Chunk bytes differ')
            out.write(data); whole.update(data); total += len(data)
    require(total == BUNDLE_BYTES and whole.hexdigest() == BUNDLE_SHA, 'Whole approved bundle differs')
    with destination.open('rb') as stream:
        require(stream.readline() == b'# v2 git bundle\n', 'Unexpected Git bundle header')
        prerequisites, heads = set(), {}
        while True:
            line = stream.readline()
            if line == b'\n':
                break
            require(line and len(line) < 4096, 'Malformed Git bundle header')
            value = line.decode().rstrip('\n')
            if value.startswith('-'):
                prerequisites.add(value[1:].split(' ', 1)[0])
            else:
                object_id, name = value.split(' ', 1)
                require(object_id not in heads, 'Duplicate bundle ref')
                heads[object_id] = name
        require(prerequisites == set(BASES) and heads == HEADS, 'Unexpected bundle heads/prerequisites')


def ensure_prerequisites():
    for label, commit in (('raw', RAW_BASE), ('code', CODE_BASE)):
        if git('cat-file', '-e', commit + '^{commit}', check=False).returncode:
            git('fetch', '--no-tags', '--depth=1', '--filter=blob:none', 'origin', commit)
        require(git('rev-parse', '--verify', commit + '^{commit}').stdout.decode().strip() == commit, 'Prerequisite unavailable')
        git('update-ref', 'refs/r48-verify/' + label + '-base', commit)


def verify_group(group, base, head, tree, expected_count):
    require(group['baseCommit'] == base and group['finalLocalCommit'] == head and group['finalTree'] == tree and
            len(group['files']) == expected_count, 'Approved inventory scope differs')
    commit = git('cat-file', '-p', head).stdout.decode()
    parents = [line[7:] for line in commit.split('\n\n', 1)[0].splitlines() if line.startswith('parent ')]
    require(parents == [base], 'Imported commit has an unexpected parent')
    require(git('rev-parse', head + '^{tree}').stdout.decode().strip() == tree, 'Imported tree differs')
    delta = git('diff-tree', '--no-commit-id', '--name-status', '-r', '--no-renames', base, head).stdout.decode().splitlines()
    observed_delta = {name: change for change, name in (line.split('\t', 1) for line in delta)}
    expected_delta = {row['path']: row['change'] for row in group['files']}
    require(len(observed_delta) == len(delta) and observed_delta == expected_delta, 'Imported changed-path inventory differs')
    tree_rows = {}
    for item in git('ls-tree', '-r', '-z', head).stdout.split(b'\0'):
        if not item:
            continue
        header, name = item.decode().split('\t', 1)
        tree_rows[name] = header.split()
    for row in group['files']:
        name = row['path']
        if head == RAW_FINAL:
            require(row['change'] == 'A' and RAW_PATH.fullmatch(name), 'Unexpected raw path or non-additive raw change')
        else:
            require(row['change'] in ('A', 'M') and (READER_PATH.fullmatch(name) or
                    (name.startswith('data/') and name[5:] in META_FILES)), 'Unexpected candidate path/change')
        require(row['mode'] == '100644' and row['type'] == 'blob' and
                tree_rows.get(name) == ['100644', 'blob', row['gitBlobSha']], 'Imported file mode or object differs')


def verify_blob_bytes(inventory):
    rows = inventory['raw']['files'] + inventory['code']['files']
    allowed = {row['gitBlobSha']: row for row in rows}
    require(len(rows) == len(allowed) == 1083, 'Unexpected allowed blob count')
    ids = git('rev-list', '--objects', '--no-object-names', RAW_FINAL, CODE_FINAL, '--not', *BASES).stdout.decode().splitlines()
    check = subprocess.run(['git', '-C', str(ROOT), 'cat-file', '--batch-check=%(objectname) %(objecttype)'],
                           input=('\n'.join(ids) + '\n').encode(), stdout=subprocess.PIPE, check=True)
    types = dict(line.split() for line in check.stdout.decode().splitlines())
    require(len(types) == 1118 and sum(value == 'commit' for value in types.values()) == 2 and
            sum(value == 'tree' for value in types.values()) == 33 and
            {key for key, value in types.items() if value == 'blob'} == set(allowed), 'Imported new-object scope differs')
    process = subprocess.Popen(['git', '-C', str(ROOT), 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    total = 0
    try:
        for object_id, row in sorted(allowed.items()):
            process.stdin.write((object_id + '\n').encode()); process.stdin.flush()
            require(process.stdout.readline().decode().strip().split() == [object_id, 'blob', str(row['bytes'])],
                    'Imported blob type/size differs')
            data = process.stdout.read(row['bytes'])
            require(len(data) == row['bytes'] and process.stdout.read(1) == b'\n' and
                    hashlib.sha256(data).hexdigest() == row['sha256'], 'Imported blob SHA-256 differs')
            total += len(data)
    finally:
        process.stdin.close()
    require(process.wait() == 0 and total == 342536075, 'Blob-byte verification did not finish')
    return total


def install_push_guard(folder):
    hooks = folder / 'hooks'; hooks.mkdir()
    guard = hooks / 'pre-push'
    guard.write_text('''#!/usr/bin/env python3
import sys
allowed = {
 'refs/heads/raw-wayback-dump': ('5ec19b5afa808e8f8f94b7dcad187f29dccf072e', {'457c2db0303d235168499efb8550956691d54ec8', '5ec19b5afa808e8f8f94b7dcad187f29dccf072e'}),
 'refs/heads/work/r48-approved-release': ('4fa2f3f61884448722e955045e9b7336cbb5d233', {'0000000000000000000000000000000000000000', '4fa2f3f61884448722e955045e9b7336cbb5d233'})
}
for line in sys.stdin:
 fields = line.split()
 if len(fields) != 4 or fields[2] not in allowed:
  sys.exit('Rejected unapproved destination')
 expected, old = allowed[fields[2]]
 if fields[1] != expected or fields[3] not in old:
  sys.exit('Rejected unexpected advertised ref transition')
''')
    guard.chmod(stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
    return hooks


def main():
    # Checkout owns the standard GITHUB_TOKEN credential. Never read or print it.
    os.environ['GIT_TERMINAL_PROMPT'] = '0'
    for name in ('GIT_TRACE', 'GIT_TRACE_PACKET', 'GIT_TRACE_CURL', 'GIT_CURL_VERBOSE', 'GIT_TRACE_SETUP'):
        os.environ.pop(name, None)
    verify_context()
    before = remote_heads()
    manifest = verified_json(HERE / 'bundle-manifest.json', MANIFEST_SHA, 128 * 1024)
    inventory = verified_json(HERE / 'approved-inventory.json', INVENTORY_SHA, 1024 * 1024)
    require(inventory['version'] == 1 and inventory['kind'] == 'approved-r48-publication-objects' and
            inventory['repository'] == REPOSITORY, 'Unexpected approved inventory')
    with tempfile.TemporaryDirectory(prefix='r48-approved-', dir=os.environ['RUNNER_TEMP']) as directory:
        temp = Path(directory)
        bundle = temp / 'approved.bundle'
        reconstruct_bundle(manifest, bundle)
        ensure_prerequisites()
        git('bundle', 'verify', str(bundle))
        imported = git('bundle', 'unbundle', str(bundle)).stdout.decode().splitlines()
        require(dict(line.split(' ', 1) for line in imported) == HEADS, 'Imported bundle refs differ')
        verify_group(inventory['raw'], RAW_BASE, RAW_FINAL, RAW_TREE, 800)
        verify_group(inventory['code'], CODE_BASE, CODE_FINAL, CODE_TREE, 283)
        total = verify_blob_bytes(inventory)
        hooks = install_push_guard(temp)
        observed = remote_heads()
        for target, final in ((RAW_REF, RAW_FINAL), (CANDIDATE_REF, CODE_FINAL)):
            if observed.get(target) != final:
                # The hook also checks receive-pack's freshly advertised old SHA.
                # Native non-force push remains a compare-and-swap at the server.
                git('-c', 'core.hooksPath=' + str(hooks), 'push', '--porcelain', 'origin', final + ':' + target)
            observed = remote_heads()
            require(observed.get(target) == final, 'Published ref did not resolve to the exact approved commit')
        result = {'version': 1, 'status': 'approved-r48-raw-and-candidate-published', 'repository': REPOSITORY,
                  'uploadCommit': os.environ['GITHUB_SHA'], 'before': before, 'after': observed,
                  'rawTree': RAW_TREE, 'candidateTree': CODE_TREE, 'bundleSha256': BUNDLE_SHA,
                  'verifiedBlobObjects': 1083, 'verifiedBlobBytes': total, 'forcePushUsed': False,
                  'mainBranchTouched': False, 'privateKeyUsed': False, 'reEncryptionPerformed': False}
        print(json.dumps(result, sort_keys=True))
        if os.environ.get('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as out:
                out.write('## Approved R48 ciphertext publication\n\n')
                out.write('- Raw: `' + RAW_FINAL + '`\n- Candidate: `' + CODE_FINAL + '`\n')
                out.write('- Exact bundle SHA-256: `' + BUNDLE_SHA + '`\n')
                out.write('- Verified 1,083 allowed blobs; no force push, private key or re-encryption.\n')
                out.write('- The main branch was not changed by this workflow.\n')


if __name__ == '__main__':
    main()
