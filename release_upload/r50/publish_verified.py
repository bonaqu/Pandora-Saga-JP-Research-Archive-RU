#!/usr/bin/env python3
"""Verify and publish one fixed ciphertext-only R50 candidate; never decrypt."""
import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

CONFIG = {'repository': 'bonaqu/Pandora-Saga-JP-Research-Archive-RU', 'uploadRef': 'refs/heads/work/r50-approved-upload', 'mainRef': 'refs/heads/bonaqu_projects', 'transferRef': 'refs/heads/work/r50-transfer', 'rawRef': 'refs/heads/raw-wayback-dump', 'candidateRef': 'refs/heads/work/r50-reviewed-candidate', 'rawPathPattern': '(?:direct-sources/source-[0-9a-f]{64}/(?:manifest\\.json|package\\.cms\\.part[0-9]{4})|editorial/[a-zA-Z0-9_-]+/(?:manifest\\.json|editorial-packets\\.cms))', 'code': {'kind': 'code', 'baseCommit': '3c8a40980e5fa11c2fa518951accd76cf6ccae8d', 'finalCommit': '33d21aba5bdd5029d325906aab053a9c77148ecf', 'finalTree': '3c32eb0db2da08bb5575e2ae148fc2b5c1bbf754', 'changedFiles': 313}, 'raw': {'kind': 'raw', 'baseCommit': '8562a1e72c2efba257437652e318b62fc739dc23', 'finalCommit': '2e878167c58a6765997db2e91aad1628cb623bbe', 'finalTree': '7e3f2b48df15a32e7265e156e097dab19e234833', 'changedFiles': 29}, 'approvedCodePaths': ['.github/workflows/pages.yml', '.github/workflows/wayback-pipeline.yml', 'CHANGELOG.md', 'GOAL.md', 'PROJECT_RULES.md', 'README.md', 'data/archive-catalog.json', 'data/assembly-progress.json', 'data/editorial-progress.json', 'data/official-navigation.json', 'data/reader-release/manifest.json', 'data/reader-release/part-000.bin', 'data/reader-release/part-001.bin', 'data/reader-release/part-002.bin', 'data/reader-release/part-003.bin', 'data/reader-release/part-004.bin', 'data/reader-release/part-005.bin', 'data/reader-release/part-006.bin', 'data/reader-release/part-007.bin', 'data/reader-release/part-008.bin', 'data/reader-release/part-009.bin', 'data/reader-release/part-010.bin', 'data/reader-release/part-011.bin', 'data/reader-release/part-012.bin', 'data/reader-release/part-013.bin', 'data/reader-release/part-014.bin', 'data/reader-release/part-015.bin', 'data/reader-release/part-016.bin', 'data/reader-release/part-017.bin', 'data/reader-release/part-018.bin', 'data/reader-release/part-019.bin', 'data/reader-release/part-020.bin', 'data/reader-release/part-021.bin', 'data/reader-release/part-022.bin', 'data/reader-release/part-023.bin', 'data/reader-release/part-024.bin', 'data/reader-release/part-025.bin', 'data/reader-release/part-026.bin', 'data/reader-release/part-027.bin', 'data/reader-release/part-028.bin', 'data/reader-release/part-029.bin', 'data/reader-release/part-030.bin', 'data/reader-release/part-031.bin', 'data/reader-release/part-032.bin', 'data/reader-release/part-033.bin', 'data/reader-release/part-034.bin', 'data/reader-release/part-035.bin', 'data/reader-release/part-036.bin', 'data/reader-release/part-037.bin', 'data/reader-release/part-038.bin', 'data/reader-release/part-039.bin', 'data/reader-release/part-040.bin', 'data/reader-release/part-041.bin', 'data/reader-release/part-042.bin', 'data/reader-release/part-043.bin', 'data/reader-release/part-044.bin', 'data/reader-release/part-045.bin', 'data/reader-release/part-046.bin', 'data/reader-release/part-047.bin', 'data/reader-release/part-048.bin', 'data/reader-release/part-049.bin', 'data/reader-release/part-050.bin', 'data/reader-release/part-051.bin', 'data/reader-release/part-052.bin', 'data/reader-release/part-053.bin', 'data/reader-release/part-054.bin', 'data/reader-release/part-055.bin', 'data/reader-release/part-056.bin', 'data/reader-release/part-057.bin', 'data/reader-release/part-058.bin', 'data/reader-release/part-059.bin', 'data/reader-release/part-060.bin', 'data/reader-release/part-061.bin', 'data/reader-release/part-062.bin', 'data/reader-release/part-063.bin', 'data/reader-release/part-064.bin', 'data/reader-release/part-065.bin', 'data/reader-release/part-066.bin', 'data/reader-release/part-067.bin', 'data/reader-release/part-068.bin', 'data/reader-release/part-069.bin', 'data/reader-release/part-070.bin', 'data/reader-release/part-071.bin', 'data/reader-release/part-072.bin', 'data/reader-release/part-073.bin', 'data/reader-release/part-074.bin', 'data/reader-release/part-075.bin', 'data/reader-release/part-076.bin', 'data/reader-release/part-077.bin', 'data/reader-release/part-078.bin', 'data/reader-release/part-079.bin', 'data/reader-release/part-080.bin', 'data/reader-release/part-081.bin', 'data/reader-release/part-082.bin', 'data/reader-release/part-083.bin', 'data/reader-release/part-084.bin', 'data/reader-release/part-085.bin', 'data/reader-release/part-086.bin', 'data/reader-release/part-087.bin', 'data/reader-release/part-088.bin', 'data/reader-release/part-089.bin', 'data/reader-release/part-090.bin', 'data/reader-release/part-091.bin', 'data/reader-release/part-092.bin', 'data/reader-release/part-093.bin', 'data/reader-release/part-094.bin', 'data/reader-release/part-095.bin', 'data/reader-release/part-096.bin', 'data/reader-release/part-097.bin', 'data/reader-release/part-098.bin', 'data/reader-release/part-099.bin', 'data/reader-release/part-100.bin', 'data/reader-release/part-101.bin', 'data/reader-release/part-102.bin', 'data/reader-release/part-103.bin', 'data/reader-release/part-104.bin', 'data/reader-release/part-105.bin', 'data/reader-release/part-106.bin', 'data/reader-release/part-107.bin', 'data/reader-release/part-108.bin', 'data/reader-release/part-109.bin', 'data/reader-release/part-110.bin', 'data/reader-release/part-111.bin', 'data/reader-release/part-112.bin', 'data/reader-release/part-113.bin', 'data/reader-release/part-114.bin', 'data/reader-release/part-115.bin', 'data/reader-release/part-116.bin', 'data/reader-release/part-117.bin', 'data/reader-release/part-118.bin', 'data/reader-release/part-119.bin', 'data/reader-release/part-120.bin', 'data/reader-release/part-121.bin', 'data/reader-release/part-122.bin', 'data/reader-release/part-123.bin', 'data/reader-release/part-124.bin', 'data/reader-release/part-125.bin', 'data/reader-release/part-126.bin', 'data/reader-release/part-127.bin', 'data/reader-release/part-128.bin', 'data/reader-release/part-129.bin', 'data/reader-release/part-130.bin', 'data/reader-release/part-131.bin', 'data/reader-release/part-132.bin', 'data/reader-release/part-133.bin', 'data/reader-release/part-134.bin', 'data/reader-release/part-135.bin', 'data/reader-release/part-136.bin', 'data/reader-release/part-137.bin', 'data/reader-release/part-138.bin', 'data/reader-release/part-139.bin', 'data/reader-release/part-140.bin', 'data/reader-release/part-141.bin', 'data/reader-release/part-142.bin', 'data/reader-release/part-143.bin', 'data/reader-release/part-144.bin', 'data/reader-release/part-145.bin', 'data/reader-release/part-146.bin', 'data/reader-release/part-147.bin', 'data/reader-release/part-148.bin', 'data/reader-release/part-149.bin', 'data/reader-release/part-150.bin', 'data/reader-release/part-151.bin', 'data/reader-release/part-152.bin', 'data/reader-release/part-153.bin', 'data/reader-release/part-154.bin', 'data/reader-release/part-155.bin', 'data/reader-release/part-156.bin', 'data/reader-release/part-157.bin', 'data/reader-release/part-158.bin', 'data/reader-release/part-159.bin', 'data/reader-release/part-160.bin', 'data/reader-release/part-161.bin', 'data/reader-release/part-162.bin', 'data/reader-release/part-163.bin', 'data/reader-release/part-164.bin', 'data/reader-release/part-165.bin', 'data/reader-release/part-166.bin', 'data/reader-release/part-167.bin', 'data/reader-release/part-168.bin', 'data/reader-release/part-169.bin', 'data/reader-release/part-170.bin', 'data/reader-release/part-171.bin', 'data/reader-release/part-172.bin', 'data/reader-release/part-173.bin', 'data/reader-release/part-174.bin', 'data/reader-release/part-175.bin', 'data/reader-release/part-176.bin', 'data/reader-release/part-177.bin', 'data/reader-release/part-178.bin', 'data/reader-release/part-179.bin', 'data/reader-release/part-180.bin', 'data/reader-release/part-181.bin', 'data/reader-release/part-182.bin', 'data/reader-release/part-183.bin', 'data/reader-release/part-184.bin', 'data/reader-release/part-185.bin', 'data/reader-release/part-186.bin', 'data/reader-release/part-187.bin', 'data/reader-release/part-188.bin', 'data/reader-release/part-189.bin', 'data/reader-release/part-190.bin', 'data/reader-release/part-191.bin', 'data/reader-release/part-192.bin', 'data/reader-release/part-193.bin', 'data/reader-release/part-194.bin', 'data/reader-release/part-195.bin', 'data/reader-release/part-196.bin', 'data/reader-release/part-197.bin', 'data/reader-release/part-198.bin', 'data/reader-release/part-199.bin', 'data/reader-release/part-200.bin', 'data/reader-release/part-201.bin', 'data/reader-release/part-202.bin', 'data/reader-release/part-203.bin', 'data/reader-release/part-204.bin', 'data/reader-release/part-205.bin', 'data/reader-release/part-206.bin', 'data/reader-release/part-207.bin', 'data/reader-release/part-208.bin', 'data/reader-release/part-209.bin', 'data/reader-release/part-210.bin', 'data/reader-release/part-211.bin', 'data/reader-release/part-212.bin', 'data/reader-release/part-213.bin', 'data/reader-release/part-214.bin', 'data/reader-release/part-215.bin', 'data/reader-release/part-216.bin', 'data/reader-release/part-217.bin', 'data/reader-release/part-218.bin', 'data/reader-release/part-219.bin', 'data/reader-release/part-220.bin', 'data/reader-release/part-221.bin', 'data/reader-release/part-222.bin', 'data/reader-release/part-223.bin', 'data/reader-release/part-224.bin', 'data/reader-release/part-225.bin', 'data/reader-release/part-226.bin', 'data/reader-release/part-227.bin', 'data/reader-release/part-228.bin', 'data/reader-release/part-229.bin', 'data/reader-release/part-230.bin', 'data/reader-release/part-231.bin', 'data/reader-release/part-232.bin', 'data/reader-release/part-233.bin', 'data/reader-release/part-234.bin', 'data/reader-release/part-235.bin', 'data/reader-release/part-236.bin', 'data/reader-release/part-237.bin', 'data/reader-release/part-238.bin', 'data/reader-release/part-239.bin', 'data/reader-release/part-240.bin', 'data/reader-release/part-241.bin', 'data/reader-release/part-242.bin', 'data/reader-release/part-243.bin', 'data/reader-release/part-244.bin', 'data/reader-release/part-245.bin', 'data/reader-release/part-246.bin', 'data/reader-release/part-247.bin', 'data/reader-release/part-248.bin', 'data/reader-release/part-249.bin', 'data/reader-release/part-250.bin', 'data/reader-release/part-251.bin', 'data/reader-release/part-252.bin', 'data/reader-release/part-253.bin', 'data/reader-release/part-254.bin', 'data/reader-release/part-255.bin', 'data/reader-release/part-256.bin', 'data/reader-release/part-257.bin', 'data/reader-release/part-258.bin', 'data/reader-release/part-259.bin', 'data/reader-release/part-260.bin', 'data/reader-release/part-261.bin', 'data/reader-release/part-262.bin', 'data/reader-release/part-263.bin', 'data/reader-release/part-264.bin', 'data/reader-release/part-265.bin', 'data/reader-release/part-266.bin', 'data/reader-release/part-267.bin', 'data/reader-release/part-268.bin', 'data/reader-release/part-269.bin', 'data/reader-release/part-270.bin', 'data/reader-release/part-271.bin', 'data/reader-release/part-272.bin', 'data/reader-release/part-273.bin', 'data/reader-release/part-274.bin', 'data/reader-release/part-275.bin', 'data/reader-release/part-276.bin', 'data/reader-release/part-277.bin', 'data/sources-extra.csv', 'data/terminology-crosswalk.json', 'docs/release-r50.md', 'localized-content/wikipedia/pandora.html', 'portal-preview/section-tables.json', 'scripts/audit_private_assets.py', 'scripts/build_private_review.py', 'scripts/check.py', 'scripts/cloud_progress.py', 'scripts/cloud_wayback.py', 'scripts/localized_official_headers.py', 'scripts/localized_official_images.py', 'scripts/reproduce_official_image_edits.cjs', 'scripts/retain_private_wayback.py', 'scripts/seal_direct_source.py', 'scripts/static_official_header.py', 'site/private-review.js', 'tests/browser-smoke.cjs', 'tests/reader-browser-history.cjs', 'tests/test_import_cloud.py', 'tests/test_import_header_localization_metadata.py', 'tests/test_import_image_localization_metadata.py', 'tests/test_import_localized_official_headers.py', 'tests/test_import_official_policy.py'], 'exactWorkflowAdditions': {'.github/workflows/pages.yml': {'anchor': '            scripts/static_official_header.py\n', 'addition': '            scripts/localized_official_headers.py\n'}}, 'exactTextReplacements': {'data/sources-extra.csv': {'before': '"300","Официальный сайт","ドワーフ","Цверг","https://pandorasaga.com/gamedata/gamedata1_3.html","2010-11-27","HTML архивной страницы получен: 2010-11-27. Найдено ссылок на оригинальные ресурсы: 21 (включая оформление и скрипты). Полный русский текст ещё не подготовлен, доступность самих файлов проверяется.","partial","A"\n', 'after': '"300","Официальный сайт","ドワーフ","Дворф","https://pandorasaga.com/gamedata/gamedata1_3.html","2010-11-27","HTML архивной страницы получен: 2010-11-27. Найдено ссылок на оригинальные ресурсы: 21 (включая оформление и скрипты). Полный русский текст ещё не подготовлен, доступность самих файлов проверяется.","partial","A"\n'}}, 'exactLiteralReplacements': {'localized-content/wikipedia/pandora.html': [{'before': '<dt data-race="ドワーフ">Цверг</dt>', 'after': '<dt data-race="ドワーフ">Дворф</dt>', 'count': 1}], 'portal-preview/section-tables.json': [{'before': '"Цверг"', 'after': '"Дворф"', 'count': 3}, {'before': '"Дух цверга"', 'after': '"Дух дворфа"', 'count': 1}]}, 'bundleSha256': 'fbb9c66b21726036865f6964a03d0a7cb9f6eb0b7b4dffe1b40300570c187cdb', 'bundleBytes': 153269255, 'manifestSha256': 'f33bb417aa60095d8feb788185b098f58ed08ef4b2306d5f7982037d5f7501a6', 'inventorySha256': '1292209e173c39d9135de0e6df9a4132de169f6b1eb7301ce65e5776b6a75d07', 'chunkBytes': 4194304, 'chunkCount': 37, 'prerequisites': ['3c8a40980e5fa11c2fa518951accd76cf6ccae8d', '8562a1e72c2efba257437652e318b62fc739dc23'], 'heads': {'refs/heads/work/r50-private-final': '33d21aba5bdd5029d325906aab053a9c77148ecf', 'refs/heads/work/r50-retention-final': '2e878167c58a6765997db2e91aad1628cb623bbe'}, 'fetchBases': ['3c8a40980e5fa11c2fa518951accd76cf6ccae8d', '8562a1e72c2efba257437652e318b62fc739dc23'], 'objectCount': 359, 'objectTypes': {'blob': 342, 'tree': 15, 'commit': 2}, 'objectBytes': 154794104, 'reviewSha256': '913c63660cff8941240e0fd81ed01363f2f6b5f5e97fbade5d7003e915315dc3', 'pages': 409, 'translated': 409}
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def require(value, message):
    if not value:
        raise RuntimeError(message)


def git(root, *args, data=None, check=True):
    p = subprocess.run(['git', '--no-replace-objects', '-C', str(root), *args], input=data,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and p.returncode:
        details = p.stderr.decode(errors='replace')[-2500:]
        if 'push' in args and '--porcelain' in args:
            # Porcelain rejection reasons are on stdout. Only push status is
            # logged; never print object contents, environment or credentials.
            details += '\nGit push status:\n' + p.stdout.decode(errors='replace')[-2500:]
        raise RuntimeError('Git operation failed: ' + details)
    return p


def sha256_file(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def read_json(path, expected, limit):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= limit,
            'Unsafe metadata file: ' + path.name)
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, 'Metadata hash differs: ' + path.name)
    return json.loads(data)


def read_header(stream):
    require(stream.readline() == b'# v2 git bundle\n', 'Expected a v2 Git bundle')
    bases, heads = [], {}
    while True:
        line = stream.readline(4097)
        require(line and len(line) <= 4096, 'Malformed bundle header')
        if line == b'\n':
            return bases, heads
        row = line.decode('utf-8').rstrip('\n')
        if row.startswith('-'):
            object_id = row[1:].split(' ', 1)[0]
            require(re.fullmatch(r'[0-9a-f]{40}', object_id) and object_id not in bases,
                    'Unexpected prerequisite')
            bases.append(object_id)
        else:
            object_id, name = row.split(' ', 1)
            require(re.fullmatch(r'[0-9a-f]{40}', object_id) and name not in heads,
                    'Unexpected bundle head')
            heads[name] = object_id


def verify_bundle_bytes(bundle, inventory, temp):
    require(bundle.is_file() and not bundle.is_symlink() and bundle.stat().st_size == CONFIG['bundleBytes'],
            'Bundle size/type differs')
    require(sha256_file(bundle) == CONFIG['bundleSha256'], 'Whole bundle SHA-256 differs')
    empty = temp / 'empty-pack-check.git'
    git(temp, 'init', '--bare', '--quiet', str(empty))
    with bundle.open('rb') as stream:
        bases, heads = read_header(stream)
        require(bases == CONFIG['prerequisites'] and heads == CONFIG['heads'],
                'Bundle heads/prerequisites differ')
        # An empty object store, no alternates, and NO --fix-thin prove all delta bases
        # reside in this pack. Parent commits may still be declared prerequisites.
        proc = subprocess.Popen(['git', '--no-replace-objects', '-C', str(empty), 'index-pack', '--stdin'],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            while data := stream.read(1024 * 1024):
                proc.stdin.write(data)
            proc.stdin.close()
            out, err = proc.stdout.read(), proc.stderr.read()
            result = proc.wait()
        finally:
            if proc.poll() is None:
                proc.kill(); proc.wait()
            for pipe in (proc.stdin, proc.stdout, proc.stderr):
                if pipe is not None and not pipe.closed:
                    pipe.close()
        require(result == 0, 'Non-thin pack validation failed: ' + err.decode(errors='replace')[-1000:])
    indexes = list((empty / 'objects' / 'pack').glob('*.idx'))
    require(len(indexes) == 1, 'Expected exactly one validated pack')
    with indexes[0].open('rb') as f:
        index_rows = subprocess.check_output(['git', 'show-index'], stdin=f).decode().splitlines()
    object_ids = [line.split()[1] for line in index_rows]
    expected = [row['gitObjectSha'] for row in inventory['objects']]
    require(len(object_ids) == len(set(object_ids)) and set(object_ids) == set(expected),
            'Packed object inventory differs')
    verify_objects(empty, inventory['objects'])


def verify_objects(root, objects):
    p = subprocess.Popen(['git', '--no-replace-objects', '-C', str(root), 'cat-file', '--batch'],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for row in objects:
            oid, kind, size = row['gitObjectSha'], row['type'], row['bytes']
            p.stdin.write((oid + '\n').encode()); p.stdin.flush()
            header = p.stdout.readline().decode().strip().split()
            require(header == [oid, kind, str(size)], 'Object type/size differs: ' + oid)
            sha, git_sha = hashlib.sha256(), hashlib.sha1(f'{kind} {size}\0'.encode())
            remaining = size
            while remaining:
                data = p.stdout.read(min(remaining, 1024 * 1024))
                require(data, 'Unexpected end of object')
                remaining -= len(data); sha.update(data); git_sha.update(data)
            require(p.stdout.read(1) == b'\n' and sha.hexdigest() == row['sha256'] and git_sha.hexdigest() == oid,
                    'Object bytes differ: ' + oid)
        p.stdin.close()
        require(p.wait() == 0, 'Object verification process failed')
    finally:
        if p.poll() is None:
            p.kill(); p.wait()
        for stream in (p.stdin, p.stdout, p.stderr):
            if stream is not None and not stream.closed:
                stream.close()


def tree_rows(root, commit):
    found = {}
    for row in git(root, 'ls-tree', '-r', '-z', commit).stdout.split(b'\0'):
        if row:
            header, name = row.decode().split('\t', 1)
            mode, kind, oid = header.split()
            found[name] = (mode, kind, oid)
    return found


def verify_group(root, group, expected):
    for key in ('baseCommit', 'finalCommit', 'finalTree', 'changedFiles'):
        require(group[key] == expected[key], 'Group binding differs: ' + key)
    base, final = group['baseCommit'], group['finalCommit']
    require(git(root, 'rev-parse', final + '^{tree}').stdout.decode().strip() == group['finalTree'],
            'Commit tree differs')
    if base != final:
        header = git(root, 'cat-file', '-p', final).stdout.decode().split('\n\n', 1)[0]
        parents = [line[7:] for line in header.splitlines() if line.startswith('parent ')]
        require(parents == [base], 'Candidate must have precisely its pinned base as parent')
    delta = git(root, 'diff-tree', '--no-commit-id', '-r', '--name-status', '--no-renames', '-z', base, final).stdout
    entries = delta.split(b'\0')[:-1]
    require(len(entries) % 2 == 0, 'Malformed changed-path inventory')
    observed = {entries[i + 1].decode(): entries[i].decode() for i in range(0, len(entries), 2)}
    approved = {row['path']: row['change'] for row in group['files']}
    require(len(observed) == len(entries) // 2 == len(group['files']) == group['changedFiles'] and observed == approved,
            'Changed-path inventory differs')
    before, after = tree_rows(root, base), tree_rows(root, final)
    for row in group['files']:
        name, change = row['path'], row['change']
        if group['kind'] == 'raw':
            require(change == 'A' and re.fullmatch(CONFIG['rawPathPattern'], name),
                    'Raw change is not an allowed addition')
        else:
            require(name in CONFIG['approvedCodePaths'], 'Unapproved code path')
            require(change in ('A', 'M', 'D'), 'Unapproved change type')
            if change == 'D':
                require(re.fullmatch(r'data/reader-release/part-[0-9]{3}\.bin', name),
                        'Only obsolete reader parts may be deleted')
        if group['kind'] == 'code' and name in CONFIG['exactWorkflowAdditions']:
            rule = CONFIG['exactWorkflowAdditions'][name]
            require(change == 'M', 'Exact recovery-toolkit workflow addition requires an existing workflow')
            original = git(root, 'show', base + ':' + name).stdout
            updated = git(root, 'show', final + ':' + name).stdout
            anchor, addition = rule['anchor'].encode(), rule['addition'].encode()
            require(original.count(anchor) == 1 and addition not in original and
                    updated == original.replace(anchor, anchor + addition, 1),
                    'Only the exact recovery-toolkit header module addition is approved for pages.yml')
        if group['kind'] == 'code' and name in CONFIG['exactTextReplacements']:
            rule = CONFIG['exactTextReplacements'][name]
            require(change == 'M', 'Exact source title replacement requires the existing CSV')
            original = git(root, 'show', base + ':' + name).stdout
            updated = git(root, 'show', final + ':' + name).stdout
            before_text, after_text = rule['before'].encode(), rule['after'].encode()
            require(original.count(before_text) == 1 and after_text not in original and
                    updated == original.replace(before_text, after_text, 1),
                    'Only the exact id-300 dwarf source title replacement is approved for sources-extra.csv')
        if group['kind'] == 'code' and name in CONFIG['exactLiteralReplacements']:
            require(change == 'M', 'Exact terminology replacement requires the existing public file')
            expected_bytes = git(root, 'show', base + ':' + name).stdout
            for rule in CONFIG['exactLiteralReplacements'][name]:
                before_text, after_text, count = rule['before'].encode(), rule['after'].encode(), rule['count']
                require(expected_bytes.count(before_text) == count, 'Pinned terminology replacement count differs: ' + name)
                expected_bytes = expected_bytes.replace(before_text, after_text, count)
            require(git(root, 'show', final + ':' + name).stdout == expected_bytes,
                    'Only the exact reviewed terminology replacements are approved: ' + name)
        if change == 'D':
            require(name not in after and before.get(name) == ('100644', 'blob', row['previousGitBlobSha']),
                    'Deleted part identity differs or remains in final tree')
        else:
            require(after.get(name) == ('100644', 'blob', row['gitBlobSha']), 'Final file mode/blob differs')
    # Retained files outside the exact raw additions are preserved automatically by
    # the complete diff comparison, including crawler state/report/imports.


def read_blob(root, commit, path, limit):
    raw = git(root, 'show', commit + ':' + path).stdout
    require(len(raw) <= limit, 'Metadata size limit')
    return raw


def verify_reader(root, code_commit):
    m = json.loads(read_blob(root, code_commit, 'data/reader-release/manifest.json', 256 * 1024))
    require(m['version'] == 1 and m['algorithm'] == 'RSA-OAEP-3072-SHA256+A256GCM', 'Reader format differs')
    require(m['zipSha256'] == CONFIG['reviewSha256'] and m['pages'] == CONFIG['pages'] and
            m['translated'] == CONFIG['translated'], 'Reader binding differs')
    require(m['ciphertextBytes'] == m['zipBytes'] + 16 and 22 <= m['zipBytes'] <= 192 * 1024 * 1024,
            'Reader length is invalid')
    require(0 < m['pages'] <= 10000 and 0 <= m['translated'] <= m['pages'] and 1 <= len(m['parts']) <= 512,
            'Reader counts are invalid')
    import base64
    require(len(base64.b64decode(m['wrappedKey'], validate=True)) == 384 and
            len(base64.b64decode(m['nonce'], validate=True)) == 12, 'Reader key/nonce sizes differ')
    names = {'data/reader-release/manifest.json'}
    total, whole = 0, hashlib.sha256()
    for i, part in enumerate(m['parts']):
        require(part['file'] == f'part-{i:03d}.bin' and 0 < part['bytes'] <= 1024 * 1024,
                'Reader part names/sizes differ')
        name = 'data/reader-release/' + part['file']; names.add(name)
        data = read_blob(root, code_commit, name, 1024 * 1024)
        require(len(data) == part['bytes'] and hashlib.sha256(data).hexdigest() == part['sha256'],
                'Reader ciphertext part differs')
        total += len(data); whole.update(data)
    require(total == m['ciphertextBytes'] and whole.hexdigest() == m['ciphertextSha256'],
            'Reader ciphertext digest differs')
    actual = {name for name in tree_rows(root, code_commit) if name.startswith('data/reader-release/')}
    require(actual == names, 'Missing or obsolete reader parts')
    catalog = json.loads(read_blob(root, code_commit, 'data/archive-catalog.json', 8 * 1024 * 1024))
    require(catalog['reviewSha256'] == m['zipSha256'] and len(catalog['pages']) == m['pages'] and
            sum(row.get('status') == 'translated' for row in catalog['pages']) == m['translated'],
            'Catalog is not bound to the exact reader release')


def verify_inventory(root, inventory):
    require(inventory['version'] == 1 and inventory['kind'] == 'approved-r50-publication-objects' and
            inventory['repository'] == CONFIG['repository'], 'Inventory identity differs')
    verify_group(root, inventory['code'], CONFIG['code'])
    verify_group(root, inventory['raw'], CONFIG['raw'])
    require(len(inventory['objects']) == CONFIG['objectCount'] and
            dict(Counter(x['type'] for x in inventory['objects'])) == CONFIG['objectTypes'] and
            sum(x['bytes'] for x in inventory['objects']) == CONFIG['objectBytes'], 'Object totals differ')
    heads = list(CONFIG['heads'].values())
    ids = git(root, 'rev-list', '--objects', '--no-object-names', *heads, '--not', *CONFIG['prerequisites']).stdout.decode().splitlines()
    require(len(ids) == len(set(ids)) and set(ids) == {x['gitObjectSha'] for x in inventory['objects']},
            'Reachable new object inventory differs')
    verify_objects(root, inventory['objects'])
    blobs = {}
    for group in (inventory['raw'], inventory['code']):
        for row in group['files']:
            if row['change'] != 'D':
                value = {'gitObjectSha': row['gitBlobSha'], 'type': 'blob', 'bytes': row['bytes'], 'sha256': row['sha256']}
                require(row['gitBlobSha'] not in blobs or blobs[row['gitBlobSha']] == value, 'Conflicting shared blob')
                blobs[row['gitBlobSha']] = value
    verify_objects(root, sorted(blobs.values(), key=lambda x: x['gitObjectSha']))
    verify_reader(root, CONFIG['code']['finalCommit'])


def reconstruct(manifest, destination):
    require(manifest['version'] == 1 and manifest['kind'] == 'approved-r50-ciphertext-git-bundle' and
            manifest['bundleSha256'] == CONFIG['bundleSha256'] and manifest['bundleBytes'] == CONFIG['bundleBytes'] and
            manifest['chunkBytes'] == CONFIG['chunkBytes'] and len(manifest['parts']) == CONFIG['chunkCount'],
            'Transfer manifest differs')
    expected_names = {f'chunk-{i:03d}.bin' for i in range(CONFIG['chunkCount'])}
    require({p.name for p in (HERE / 'chunks').iterdir()} == expected_names, 'Unexpected transfer chunks')
    total = 0
    with destination.open('xb') as out:
        for i, row in enumerate(manifest['parts']):
            name = f'chunk-{i:03d}.bin'
            require(row['file'] == name and row['path'] == 'release_upload/r50/chunks/' + name,
                    'Transfer chunk path/order differs')
            p = HERE / 'chunks' / name
            require(p.is_file() and not p.is_symlink() and p.stat().st_size == row['bytes'] ==
                    min(CONFIG['chunkBytes'], CONFIG['bundleBytes'] - total), 'Chunk size/type differs')
            data = p.read_bytes()
            require(hashlib.sha256(data).hexdigest() == row['sha256'] and
                    hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest() == row['gitBlobSha'],
                    'Transfer chunk bytes differ')
            out.write(data); total += len(data)
    require(total == CONFIG['bundleBytes'], 'Transfer total differs')


def remote_heads(root):
    main_ref, raw_ref, code_ref = CONFIG['mainRef'], CONFIG['rawRef'], CONFIG['candidateRef']
    output = git(root, 'ls-remote', '--heads', 'origin', main_ref, raw_ref, code_ref).stdout.decode()
    found = {}
    for line in output.splitlines():
        oid, name = line.split('\t', 1)
        require(name in (main_ref, raw_ref, code_ref) and name not in found and re.fullmatch(r'[0-9a-f]{40}', oid),
                'Unexpected remote ref response')
        found[name] = oid
    require(found.get(main_ref) == CONFIG['code']['baseCommit'], 'Main branch advanced; stop and prepare a reviewed update')
    require(found.get(raw_ref) in (CONFIG['raw']['baseCommit'], CONFIG['raw']['finalCommit']),
            'Raw crawler advanced; stop and prepare a reviewed additive update')
    require(found.get(code_ref) in (None, CONFIG['code']['finalCommit']), 'Candidate ref differs')
    return found


def workflow_context(root):
    require(os.environ.get('GITHUB_REPOSITORY') == CONFIG['repository'] and
            os.environ.get('GITHUB_EVENT_NAME') == 'push' and os.environ.get('GITHUB_REF') == CONFIG['uploadRef'] and
            os.environ.get('GITHUB_SERVER_URL') == 'https://github.com', 'Unexpected workflow context')
    require(Path(os.environ['GITHUB_WORKSPACE']).resolve() == root and
            git(root, 'rev-parse', 'HEAD').stdout.decode().strip() == os.environ.get('GITHUB_SHA'),
            'Unexpected checked-out commit/root')
    require(not git(root, 'status', '--porcelain', '--untracked-files=all').stdout, 'Checkout must be clean')
    origin = urlsplit(git(root, 'remote', 'get-url', 'origin').stdout.decode().strip())
    require(origin.scheme == 'https' and origin.hostname == 'github.com' and not origin.username and not origin.password and
            origin.path.strip('/') in (CONFIG['repository'], CONFIG['repository'] + '.git') and
            not origin.query and not origin.fragment, 'Unexpected origin')


def push_guard(temp):
    allowed = {CONFIG['candidateRef']: (CONFIG['code']['finalCommit'],
               ['0' * 40, CONFIG['code']['finalCommit']])}
    if CONFIG['raw']['baseCommit'] != CONFIG['raw']['finalCommit']:
        allowed[CONFIG['rawRef']] = (CONFIG['raw']['finalCommit'],
                                    [CONFIG['raw']['baseCommit'], CONFIG['raw']['finalCommit']])
    hooks = temp / 'hooks'; hooks.mkdir()
    guard = hooks / 'pre-push'
    guard.write_text('#!/usr/bin/env python3\nimport sys\nallowed = ' + repr(allowed) + '\n'
                     'for line in sys.stdin:\n'
                     ' fields = line.split()\n'
                     ' if len(fields) != 4 or fields[2] not in allowed:\n'
                     '  sys.exit("Rejected destination")\n'
                     ' final, old = allowed[fields[2]]\n'
                     ' if fields[1] != final or fields[3] not in old:\n'
                     '  sys.exit("Rejected ref transition")\n')
    guard.chmod(stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
    return hooks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-only', action='store_true')
    parser.add_argument('--repo', type=Path)
    parser.add_argument('--bundle', type=Path)
    args = parser.parse_args()
    require(args.verify_only or not (args.repo or args.bundle), 'Overrides require --verify-only')
    root = args.repo.resolve() if args.verify_only and args.repo else ROOT
    for name in ('GIT_TRACE', 'GIT_TRACE_PACKET', 'GIT_TRACE_CURL', 'GIT_CURL_VERBOSE', 'GIT_TRACE_SETUP',
                 'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES'):
        os.environ.pop(name, None)
    os.environ['GIT_TERMINAL_PROMPT'] = '0'
    if not args.verify_only:
        workflow_context(root)
        before = remote_heads(root)
    manifest = read_json(HERE / 'bundle-manifest.json', CONFIG['manifestSha256'], 256 * 1024)
    inventory = read_json(HERE / 'approved-inventory.json', CONFIG['inventorySha256'], 8 * 1024 * 1024)
    with tempfile.TemporaryDirectory(prefix='r50-verified-', dir=os.environ.get('RUNNER_TEMP')) as directory:
        temp = Path(directory)
        bundle = args.bundle.resolve() if args.bundle else temp / 'approved.bundle'
        if not args.bundle:
            reconstruct(manifest, bundle)
        verify_bundle_bytes(bundle, inventory, temp)
        if not args.verify_only:
            for commit in CONFIG['fetchBases']:
                if git(root, 'cat-file', '-e', commit + '^{commit}', check=False).returncode:
                    git(root, 'fetch', '--no-tags', '--depth=1', '--filter=blob:none', 'origin', commit)
                require(git(root, 'rev-parse', commit + '^{commit}').stdout.decode().strip() == commit,
                        'Prerequisite is unavailable')
            git(root, 'bundle', 'verify', str(bundle))
            result = git(root, 'bundle', 'unbundle', str(bundle)).stdout.decode().splitlines()
            require({name: oid for oid, name in (line.split(' ', 1) for line in result)} == CONFIG['heads'],
                    'Unbundled heads differ')
        else:
            git(root, 'bundle', 'verify', str(bundle))
        verify_inventory(root, inventory)
        receipt = {'version': 1, 'repository': CONFIG['repository'], 'bundleSha256': CONFIG['bundleSha256'],
                   'reviewSha256': CONFIG['reviewSha256'], 'pages': CONFIG['pages'],
                   'verifiedObjects': CONFIG['objectCount'], 'nonThinPackVerified': True,
                   'privateKeyUsed': False, 'forcePushUsed': False, 'mainBranchTouched': False}
        if args.verify_only:
            receipt['status'] = 'verified-offline-no-remote-writes'
        else:
            hooks = push_guard(temp)
            observed = remote_heads(root)
            transitions = []
            if CONFIG['raw']['baseCommit'] != CONFIG['raw']['finalCommit']:
                transitions.append((CONFIG['rawRef'], CONFIG['raw']['finalCommit']))
            transitions.append((CONFIG['candidateRef'], CONFIG['code']['finalCommit']))
            for ref, final in transitions:
                if observed.get(ref) != final:
                    git(root, '-c', 'core.hooksPath=' + str(hooks), 'push', '--porcelain', 'origin', final + ':' + ref)
                observed = remote_heads(root)
                require(observed.get(ref) == final, 'Published ref differs')
            receipt.update(status='verified-r50-raw-and-candidate-published', before=before, after=observed,
                           uploadCommit=os.environ['GITHUB_SHA'])
        print(json.dumps(receipt, sort_keys=True))
        if not args.verify_only and os.environ.get('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as out:
                out.write('## Verified R50 ciphertext publication\n\n')
                out.write('```json\n' + json.dumps(receipt, indent=2, sort_keys=True) + '\n```\n')


if __name__ == '__main__':
    main()
