#!/usr/bin/env python3
"""Verify and publish one fixed ciphertext-only R51 candidate; never decrypt."""
import argparse
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

CONFIG = {'repository': 'bonaqu/Pandora-Saga-JP-Research-Archive-RU', 'uploadRef': 'refs/heads/work/r51-approved-upload', 'mainRef': 'refs/heads/bonaqu_projects', 'transferRef': 'refs/heads/work/r51-transfer', 'rawRef': 'refs/heads/raw-wayback-dump', 'candidateRef': 'refs/heads/work/r51-reviewed-candidate', 'rawPathPattern': '(?:direct-sources/source-[0-9a-f]{64}/(?:manifest\\.json|package\\.cms\\.part[0-9]{4})|editorial/[a-zA-Z0-9_-]+/(?:manifest\\.json|editorial-packets\\.cms))', 'code': {'kind': 'code', 'baseCommit': 'dba94c9e3a5e91a39dce692d15e10e3f65bc5845', 'finalCommit': '5ebcfa6a7914c5e2a64e2817f5b619e2303a62d3', 'finalTree': 'db788b896192743c31d03107371adcd0b616d8b4', 'changedFiles': 320}, 'raw': {'kind': 'raw', 'baseCommit': 'bd9b1e79698b965f2b3e27c32efa9a27415f6801', 'finalCommit': '0d5fdc5917fd76ea2c944d5811e88ffd26fc15cb', 'finalTree': '137b6661d83080934c98080bd53e22b23ecbdece', 'changedFiles': 377}, 'approvedCodePaths': ['.github/workflows/pages.yml', 'CHANGELOG.md', 'README.md', 'data/archive-catalog.json', 'data/assembly-progress.json', 'data/editorial-progress.json', 'data/fan-navigation-priorities.json', 'data/fan-visual-priorities.json', 'data/official-navigation-priorities.json', 'data/official-visual-priorities.json', 'data/reader-release/manifest.json', 'data/reader-release/part-000.bin', 'data/reader-release/part-001.bin', 'data/reader-release/part-002.bin', 'data/reader-release/part-003.bin', 'data/reader-release/part-004.bin', 'data/reader-release/part-005.bin', 'data/reader-release/part-006.bin', 'data/reader-release/part-007.bin', 'data/reader-release/part-008.bin', 'data/reader-release/part-009.bin', 'data/reader-release/part-010.bin', 'data/reader-release/part-011.bin', 'data/reader-release/part-012.bin', 'data/reader-release/part-013.bin', 'data/reader-release/part-014.bin', 'data/reader-release/part-015.bin', 'data/reader-release/part-016.bin', 'data/reader-release/part-017.bin', 'data/reader-release/part-018.bin', 'data/reader-release/part-019.bin', 'data/reader-release/part-020.bin', 'data/reader-release/part-021.bin', 'data/reader-release/part-022.bin', 'data/reader-release/part-023.bin', 'data/reader-release/part-024.bin', 'data/reader-release/part-025.bin', 'data/reader-release/part-026.bin', 'data/reader-release/part-027.bin', 'data/reader-release/part-028.bin', 'data/reader-release/part-029.bin', 'data/reader-release/part-030.bin', 'data/reader-release/part-031.bin', 'data/reader-release/part-032.bin', 'data/reader-release/part-033.bin', 'data/reader-release/part-034.bin', 'data/reader-release/part-035.bin', 'data/reader-release/part-036.bin', 'data/reader-release/part-037.bin', 'data/reader-release/part-038.bin', 'data/reader-release/part-039.bin', 'data/reader-release/part-040.bin', 'data/reader-release/part-041.bin', 'data/reader-release/part-042.bin', 'data/reader-release/part-043.bin', 'data/reader-release/part-044.bin', 'data/reader-release/part-045.bin', 'data/reader-release/part-046.bin', 'data/reader-release/part-047.bin', 'data/reader-release/part-048.bin', 'data/reader-release/part-049.bin', 'data/reader-release/part-050.bin', 'data/reader-release/part-051.bin', 'data/reader-release/part-052.bin', 'data/reader-release/part-053.bin', 'data/reader-release/part-054.bin', 'data/reader-release/part-055.bin', 'data/reader-release/part-056.bin', 'data/reader-release/part-057.bin', 'data/reader-release/part-058.bin', 'data/reader-release/part-059.bin', 'data/reader-release/part-060.bin', 'data/reader-release/part-061.bin', 'data/reader-release/part-062.bin', 'data/reader-release/part-063.bin', 'data/reader-release/part-064.bin', 'data/reader-release/part-065.bin', 'data/reader-release/part-066.bin', 'data/reader-release/part-067.bin', 'data/reader-release/part-068.bin', 'data/reader-release/part-069.bin', 'data/reader-release/part-070.bin', 'data/reader-release/part-071.bin', 'data/reader-release/part-072.bin', 'data/reader-release/part-073.bin', 'data/reader-release/part-074.bin', 'data/reader-release/part-075.bin', 'data/reader-release/part-076.bin', 'data/reader-release/part-077.bin', 'data/reader-release/part-078.bin', 'data/reader-release/part-079.bin', 'data/reader-release/part-080.bin', 'data/reader-release/part-081.bin', 'data/reader-release/part-082.bin', 'data/reader-release/part-083.bin', 'data/reader-release/part-084.bin', 'data/reader-release/part-085.bin', 'data/reader-release/part-086.bin', 'data/reader-release/part-087.bin', 'data/reader-release/part-088.bin', 'data/reader-release/part-089.bin', 'data/reader-release/part-090.bin', 'data/reader-release/part-091.bin', 'data/reader-release/part-092.bin', 'data/reader-release/part-093.bin', 'data/reader-release/part-094.bin', 'data/reader-release/part-095.bin', 'data/reader-release/part-096.bin', 'data/reader-release/part-097.bin', 'data/reader-release/part-098.bin', 'data/reader-release/part-099.bin', 'data/reader-release/part-100.bin', 'data/reader-release/part-101.bin', 'data/reader-release/part-102.bin', 'data/reader-release/part-103.bin', 'data/reader-release/part-104.bin', 'data/reader-release/part-105.bin', 'data/reader-release/part-106.bin', 'data/reader-release/part-107.bin', 'data/reader-release/part-108.bin', 'data/reader-release/part-109.bin', 'data/reader-release/part-110.bin', 'data/reader-release/part-111.bin', 'data/reader-release/part-112.bin', 'data/reader-release/part-113.bin', 'data/reader-release/part-114.bin', 'data/reader-release/part-115.bin', 'data/reader-release/part-116.bin', 'data/reader-release/part-117.bin', 'data/reader-release/part-118.bin', 'data/reader-release/part-119.bin', 'data/reader-release/part-120.bin', 'data/reader-release/part-121.bin', 'data/reader-release/part-122.bin', 'data/reader-release/part-123.bin', 'data/reader-release/part-124.bin', 'data/reader-release/part-125.bin', 'data/reader-release/part-126.bin', 'data/reader-release/part-127.bin', 'data/reader-release/part-128.bin', 'data/reader-release/part-129.bin', 'data/reader-release/part-130.bin', 'data/reader-release/part-131.bin', 'data/reader-release/part-132.bin', 'data/reader-release/part-133.bin', 'data/reader-release/part-134.bin', 'data/reader-release/part-135.bin', 'data/reader-release/part-136.bin', 'data/reader-release/part-137.bin', 'data/reader-release/part-138.bin', 'data/reader-release/part-139.bin', 'data/reader-release/part-140.bin', 'data/reader-release/part-141.bin', 'data/reader-release/part-142.bin', 'data/reader-release/part-143.bin', 'data/reader-release/part-144.bin', 'data/reader-release/part-145.bin', 'data/reader-release/part-146.bin', 'data/reader-release/part-147.bin', 'data/reader-release/part-148.bin', 'data/reader-release/part-149.bin', 'data/reader-release/part-150.bin', 'data/reader-release/part-151.bin', 'data/reader-release/part-152.bin', 'data/reader-release/part-153.bin', 'data/reader-release/part-154.bin', 'data/reader-release/part-155.bin', 'data/reader-release/part-156.bin', 'data/reader-release/part-157.bin', 'data/reader-release/part-158.bin', 'data/reader-release/part-159.bin', 'data/reader-release/part-160.bin', 'data/reader-release/part-161.bin', 'data/reader-release/part-162.bin', 'data/reader-release/part-163.bin', 'data/reader-release/part-164.bin', 'data/reader-release/part-165.bin', 'data/reader-release/part-166.bin', 'data/reader-release/part-167.bin', 'data/reader-release/part-168.bin', 'data/reader-release/part-169.bin', 'data/reader-release/part-170.bin', 'data/reader-release/part-171.bin', 'data/reader-release/part-172.bin', 'data/reader-release/part-173.bin', 'data/reader-release/part-174.bin', 'data/reader-release/part-175.bin', 'data/reader-release/part-176.bin', 'data/reader-release/part-177.bin', 'data/reader-release/part-178.bin', 'data/reader-release/part-179.bin', 'data/reader-release/part-180.bin', 'data/reader-release/part-181.bin', 'data/reader-release/part-182.bin', 'data/reader-release/part-183.bin', 'data/reader-release/part-184.bin', 'data/reader-release/part-185.bin', 'data/reader-release/part-186.bin', 'data/reader-release/part-187.bin', 'data/reader-release/part-188.bin', 'data/reader-release/part-189.bin', 'data/reader-release/part-190.bin', 'data/reader-release/part-191.bin', 'data/reader-release/part-192.bin', 'data/reader-release/part-193.bin', 'data/reader-release/part-194.bin', 'data/reader-release/part-195.bin', 'data/reader-release/part-196.bin', 'data/reader-release/part-197.bin', 'data/reader-release/part-198.bin', 'data/reader-release/part-199.bin', 'data/reader-release/part-200.bin', 'data/reader-release/part-201.bin', 'data/reader-release/part-202.bin', 'data/reader-release/part-203.bin', 'data/reader-release/part-204.bin', 'data/reader-release/part-205.bin', 'data/reader-release/part-206.bin', 'data/reader-release/part-207.bin', 'data/reader-release/part-208.bin', 'data/reader-release/part-209.bin', 'data/reader-release/part-210.bin', 'data/reader-release/part-211.bin', 'data/reader-release/part-212.bin', 'data/reader-release/part-213.bin', 'data/reader-release/part-214.bin', 'data/reader-release/part-215.bin', 'data/reader-release/part-216.bin', 'data/reader-release/part-217.bin', 'data/reader-release/part-218.bin', 'data/reader-release/part-219.bin', 'data/reader-release/part-220.bin', 'data/reader-release/part-221.bin', 'data/reader-release/part-222.bin', 'data/reader-release/part-223.bin', 'data/reader-release/part-224.bin', 'data/reader-release/part-225.bin', 'data/reader-release/part-226.bin', 'data/reader-release/part-227.bin', 'data/reader-release/part-228.bin', 'data/reader-release/part-229.bin', 'data/reader-release/part-230.bin', 'data/reader-release/part-231.bin', 'data/reader-release/part-232.bin', 'data/reader-release/part-233.bin', 'data/reader-release/part-234.bin', 'data/reader-release/part-235.bin', 'data/reader-release/part-236.bin', 'data/reader-release/part-237.bin', 'data/reader-release/part-238.bin', 'data/reader-release/part-239.bin', 'data/reader-release/part-240.bin', 'data/reader-release/part-241.bin', 'data/reader-release/part-242.bin', 'data/reader-release/part-243.bin', 'data/reader-release/part-244.bin', 'data/reader-release/part-245.bin', 'data/reader-release/part-246.bin', 'data/reader-release/part-247.bin', 'data/reader-release/part-248.bin', 'data/reader-release/part-249.bin', 'data/reader-release/part-250.bin', 'data/reader-release/part-251.bin', 'data/reader-release/part-252.bin', 'data/reader-release/part-253.bin', 'data/reader-release/part-254.bin', 'data/reader-release/part-255.bin', 'data/reader-release/part-256.bin', 'data/reader-release/part-257.bin', 'data/reader-release/part-258.bin', 'data/reader-release/part-259.bin', 'data/reader-release/part-260.bin', 'data/reader-release/part-261.bin', 'data/reader-release/part-262.bin', 'data/reader-release/part-263.bin', 'data/reader-release/part-264.bin', 'data/reader-release/part-265.bin', 'data/reader-release/part-266.bin', 'data/reader-release/part-267.bin', 'data/reader-release/part-268.bin', 'data/reader-release/part-269.bin', 'data/reader-release/part-270.bin', 'data/reader-release/part-271.bin', 'data/reader-release/part-272.bin', 'data/reader-release/part-273.bin', 'data/reader-release/part-274.bin', 'data/reader-release/part-275.bin', 'data/reader-release/part-276.bin', 'data/reader-release/part-277.bin', 'data/reader-release/part-278.bin', 'data/reader-release/part-279.bin', 'data/reader-release/part-280.bin', 'data/reader-release/part-281.bin', 'data/reader-release/part-282.bin', 'data/reader-release/part-283.bin', 'data/reader-release/part-284.bin', 'data/reader-release/part-285.bin', 'data/reader-release/part-286.bin', 'data/reader-release/part-287.bin', 'data/reader-release/part-288.bin', 'docs/release-r51.md', 'scripts/archive_catalog.py', 'scripts/audit_private_assets.py', 'scripts/build_private_review.py', 'scripts/check.py', 'scripts/clean_wayback_html.py', 'scripts/dom_translation.py', 'scripts/export_editorial_overlays.py', 'scripts/official_2020_header.py', 'scripts/restore_editorial.py', 'scripts/retained_official_styles.py', 'tests/test_import_additional_attributes.py', 'tests/test_import_archive_catalog.py', 'tests/test_import_image_localization_metadata.py', 'tests/test_import_late_presentation_metadata.py', 'tests/test_import_latest_entry_metadata.py', 'tests/test_import_official_2020_header.py', 'tests/test_import_official_layout.py', 'tests/test_import_retained_official_styles.py', 'tests/test_import_source_edition_metadata.py'], 'exactWorkflowAdditions': {'.github/workflows/pages.yml': {'anchor': '            scripts/localized_official_headers.py\n', 'addition': '            scripts/official_2020_header.py\n            scripts/retained_official_styles.py\n'}}, 'bundleSha256': 'c53a8a7cb70d9baa85697dfd2d3c3b3bc1c16db63a6e617d490ff4b88463ad91', 'bundleBytes': 248152010, 'manifestSha256': 'c3f1d6de6dd60ef72c3404bb308886e9239394e8e35c092a602232c5006fd709', 'inventorySha256': 'fe92a5033ac70215ec9bf2dfdea325261290673f9fdfbfc28905661eefd4f33b', 'chunkBytes': 4194304, 'chunkCount': 60, 'prerequisites': ['dba94c9e3a5e91a39dce692d15e10e3f65bc5845', 'bd9b1e79698b965f2b3e27c32efa9a27415f6801'], 'heads': {'refs/heads/work/r51-private-final': '5ebcfa6a7914c5e2a64e2817f5b619e2303a62d3', 'refs/heads/work/r51-retention-final': '0d5fdc5917fd76ea2c944d5811e88ffd26fc15cb'}, 'fetchBases': ['dba94c9e3a5e91a39dce692d15e10e3f65bc5845', 'bd9b1e79698b965f2b3e27c32efa9a27415f6801'], 'objectCount': 715, 'objectTypes': {'blob': 697, 'commit': 2, 'tree': 16}, 'objectBytes': 249201654, 'reviewSha256': '86920a43c4a1838ef0cf0958d484c3558e3afa56df42638fcf827955010093f4', 'pages': 431, 'translated': 431}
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
                    'Only the exact recovery-toolkit late-presentation module additions is approved for pages.yml')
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
    require(inventory['version'] == 1 and inventory['kind'] == 'approved-r51-publication-objects' and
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
    require(manifest['version'] == 1 and manifest['kind'] == 'approved-r51-ciphertext-git-bundle' and
            manifest['bundleSha256'] == CONFIG['bundleSha256'] and manifest['bundleBytes'] == CONFIG['bundleBytes'] and
            manifest['chunkBytes'] == CONFIG['chunkBytes'] and len(manifest['parts']) == CONFIG['chunkCount'],
            'Transfer manifest differs')
    expected_names = {f'chunk-{i:03d}.bin' for i in range(CONFIG['chunkCount'])}
    require({p.name for p in (HERE / 'chunks').iterdir()} == expected_names, 'Unexpected transfer chunks')
    total = 0
    with destination.open('xb') as out:
        for i, row in enumerate(manifest['parts']):
            name = f'chunk-{i:03d}.bin'
            require(row['file'] == name and row['path'] == 'release_upload/r51/chunks/' + name,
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
    # Actions may move only the additive raw ref. The code ref is created by
    # the existing official connector after exact object verification.
    allowed = {}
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


def code_commit_payload(root):
    """Represent the pinned unsigned commit exactly, before any remote write."""
    expected = CONFIG['code']
    raw = git(root, 'cat-file', 'commit', expected['finalCommit']).stdout
    text = raw.decode('utf-8')
    header, message = text.split('\n\n', 1)
    lines = header.splitlines()
    require(len(lines) == 4 and lines[:2] == ['tree ' + expected['finalTree'], 'parent ' + expected['baseCommit']],
            'Code object upload supports only the exact unsigned single-parent commit')
    require(message.endswith('\n') and not message.endswith('\n\n') and '\r' not in message and '\0' not in message,
            'Use a canonical single-newline commit message')
    identities = {}
    for role, line in zip(('author', 'committer'), lines[2:]):
        match = re.fullmatch(role + r' ([^<>\n]+) <([^<>\n]+)> ([0-9]+) ([+-])([0-9]{2})([0-9]{2})', line)
        require(match is not None, 'Unsupported commit identity')
        name, email, seconds, sign, hour, minute = match.groups()
        require(int(hour) < 24 and int(minute) < 60 and not (sign == '-' and hour == minute == '00'),
                'Unsupported commit timezone')
        offset = (int(hour) * 60 + int(minute)) * (-1 if sign == '-' else 1)
        date = datetime.fromtimestamp(int(seconds), timezone(timedelta(minutes=offset)))
        require(str(int(date.timestamp())) == seconds, 'Commit timestamp does not round-trip')
        identities[role] = {'name': name, 'email': email, 'date': date.isoformat(timespec='seconds')}
    payload = {'message': message, 'tree': expected['finalTree'], 'parents': [expected['baseCommit']], **identities}
    reconstructed = 'tree ' + payload['tree'] + '\nparent ' + payload['parents'][0] + '\n'
    for role in ('author', 'committer'):
        item = payload[role]; date = datetime.fromisoformat(item['date'])
        reconstructed += f"{role} {item['name']} <{item['email']}> {int(date.timestamp())} {date.strftime('%z')}\n"
    reconstructed = (reconstructed + '\n' + message).encode()
    require(reconstructed == raw and hashlib.sha1(f'commit {len(raw)}\0'.encode() + raw).hexdigest() == expected['finalCommit'],
            'REST commit payload differs from the exact approved Git object')
    return payload


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


_last_api_write = 0.0


def object_api(method, kind, oid=None, payload=None):
    """Use only documented object endpoints; there is deliberately no refs API."""
    global _last_api_write
    require(kind in ('blobs', 'trees', 'commits') and method in ('GET', 'POST'), 'Unsupported Git object endpoint')
    require((method == 'GET' and isinstance(oid, str) and re.fullmatch(r'[0-9a-f]{40}', oid) and payload is None) or
            (method == 'POST' and oid is None and isinstance(payload, dict)), 'Unexpected Git object request')
    token = os.environ.get('R51_GITHUB_TOKEN')
    require(isinstance(token, str) and bool(token), 'The workflow-provided Contents token is unavailable')
    url = 'https://api.github.com/repos/' + CONFIG['repository'] + '/git/' + kind + ('/' + oid if oid else '')
    body = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode() if payload is not None else None
    require(body is None or len(body) <= 12 * 1024 * 1024, 'Git object API payload exceeds the reviewed limit')
    request = Request(url, data=body, method=method, headers={
        'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2026-03-10', 'Content-Type': 'application/json',
        'User-Agent': 'pandora-r51-reviewed-object-publisher'})
    if method == 'POST':
        # Stay below GitHub's documented content-creation secondary limits.
        delay = max(0.0, 1.1 - (time.monotonic() - _last_api_write))
        if delay:
            time.sleep(delay)
        _last_api_write = time.monotonic()
    try:
        # Default certificate validation and no redirects: credentials cannot
        # leave the fixed GitHub API origin/repository through a redirect.
        with build_opener(NoRedirect()).open(request, timeout=60) as response:
            require(response.status == (200 if method == 'GET' else 201) and response.geturl() == url,
                    'Unexpected Git object API response')
            raw = response.read(12 * 1024 * 1024 + 1)
            require(len(raw) <= 12 * 1024 * 1024, 'Git object response exceeds the reviewed limit')
            result = json.loads(raw)
            require(isinstance(result, dict), 'Git object response must be an object')
            return result
    except HTTPError as error:
        if method == 'GET' and error.code == 404:
            error.close()
            return None
        # Never log the body, headers, token, or object content. No automatic
        # retry, alternative credentials, or permission escalation is attempted.
        request_id = error.headers.get('x-github-request-id', '')
        request_id = request_id if re.fullmatch(r'[A-Za-z0-9:-]{0,100}', request_id) else '[unavailable]'
        status = error.code
        error.close()
        raise RuntimeError(f'GitHub object API {method} {kind} failed: HTTP {status}; request {request_id}') from None
    except URLError:
        raise RuntimeError('TLS-validating GitHub object API transport failed; no retry attempted') from None


def verify_remote_code_commit(value):
    expected = CONFIG['code']
    require(isinstance(value, dict) and value.get('sha') == expected['finalCommit'] and
            value.get('tree', {}).get('sha') == expected['finalTree'] and
            [row.get('sha') for row in value.get('parents', [])] == [expected['baseCommit']],
            'Remote code commit/tree/sole parent differs from the exact approved object')


def upload_code_objects(root, inventory):
    """Create pinned code objects, without creating or changing any reference."""
    payload = code_commit_payload(root)
    existing = object_api('GET', 'commits', CONFIG['code']['finalCommit'])
    if existing is not None:
        verify_remote_code_commit(existing)
        return {'commit': CONFIG['code']['finalCommit'], 'tree': CONFIG['code']['finalTree'],
                'existingCommitVerified': True, 'newBlobs': 0, 'existingBlobs': 0,
                'codeRefWritten': False}
    blobs = {row['gitBlobSha']: row for row in inventory['code']['files'] if row['change'] != 'D'}
    counts = {'newBlobs': 0, 'existingBlobs': 0}
    for oid, row in sorted(blobs.items()):
        local = git(root, 'cat-file', 'blob', oid).stdout
        require(len(local) == row['bytes'] and hashlib.sha256(local).hexdigest() == row['sha256'] and
                hashlib.sha1(f'blob {len(local)}\0'.encode() + local).hexdigest() == oid,
                'Code blob changed before API upload')
        existing = object_api('GET', 'blobs', oid)
        if existing is not None:
            require(existing.get('sha') == oid and existing.get('encoding') == 'base64', 'Unexpected existing code blob')
            retained = base64.b64decode(''.join(existing.get('content', '').split()), validate=True)
            require(retained == local, 'Existing remote code blob differs')
            counts['existingBlobs'] += 1
        else:
            created = object_api('POST', 'blobs', payload={'encoding': 'base64', 'content': base64.b64encode(local).decode('ascii')})
            require(created.get('sha') == oid, 'Uploaded code blob SHA differs')
            counts['newBlobs'] += 1
        if sum(counts.values()) % 25 == 0:
            print(json.dumps({'phase': 'code-objects', 'verifiedBlobs': sum(counts.values()), 'totalBlobs': len(blobs)}), file=sys.stderr)
    base_tree = git(root, 'rev-parse', CONFIG['code']['baseCommit'] + '^{tree}').stdout.decode().strip()
    entries = [{'path': row['path'], 'mode': '100644', 'type': 'blob',
                'sha': None if row['change'] == 'D' else row['gitBlobSha']} for row in inventory['code']['files']]
    created = object_api('POST', 'trees', payload={'base_tree': base_tree, 'tree': entries})
    require(created.get('sha') == CONFIG['code']['finalTree'], 'Uploaded code tree SHA differs')
    created = object_api('POST', 'commits', payload=payload)
    verify_remote_code_commit(created)
    verified = object_api('GET', 'commits', CONFIG['code']['finalCommit'])
    verify_remote_code_commit(verified)
    return {'commit': CONFIG['code']['finalCommit'], 'tree': CONFIG['code']['finalTree'],
            'existingCommitVerified': False, **counts, 'codeRefWritten': False}


def candidate_handoff():
    return {'operation': 'root-official-connector-create-branch', 'repository': CONFIG['repository'],
            'connectorTool': 'mcp__codex_apps__github_create_branch',
            'connectorArguments': {'repository_full_name': CONFIG['repository'],
                                   'branch_name': CONFIG['candidateRef'].removeprefix('refs/heads/'),
                                   'sha': CONFIG['code']['finalCommit']},
            'request': {'ref': CONFIG['candidateRef'], 'sha': CONFIG['code']['finalCommit']},
            'expectedMain': CONFIG['code']['baseCommit'], 'expectedRaw': CONFIG['raw']['finalCommit'],
            'allowedExistingCandidate': [None, CONFIG['code']['finalCommit']],
            'expectedTree': CONFIG['code']['finalTree'], 'mainBranchTouched': False}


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
    with tempfile.TemporaryDirectory(prefix='r51-verified-', dir=os.environ.get('RUNNER_TEMP')) as directory:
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
        code_commit_payload(root)
        receipt = {'version': 1, 'repository': CONFIG['repository'], 'bundleSha256': CONFIG['bundleSha256'],
                   'reviewSha256': CONFIG['reviewSha256'], 'pages': CONFIG['pages'],
                   'verifiedObjects': CONFIG['objectCount'], 'nonThinPackVerified': True,
                   'privateKeyUsed': False, 'forcePushUsed': False, 'mainBranchTouched': False,
                   'candidateHandoff': candidate_handoff()}
        if args.verify_only:
            receipt['status'] = 'verified-offline-no-remote-writes'
        else:
            hooks = push_guard(temp)
            observed = remote_heads(root)
            transitions = []
            if CONFIG['raw']['baseCommit'] != CONFIG['raw']['finalCommit']:
                transitions.append((CONFIG['rawRef'], CONFIG['raw']['finalCommit']))
            for ref, final in transitions:
                if observed.get(ref) != final:
                    git(root, '-c', 'core.hooksPath=' + str(hooks), 'push', '--porcelain', 'origin', final + ':' + ref)
                observed = remote_heads(root)
                require(observed.get(ref) == final, 'Published ref differs')
            code_objects = upload_code_objects(root, inventory)
            observed = remote_heads(root)
            require(observed.get(CONFIG['rawRef']) == CONFIG['raw']['finalCommit'], 'Published raw ref differs')
            ready = observed.get(CONFIG['candidateRef']) == CONFIG['code']['finalCommit']
            receipt.update(status='verified-r51-raw-and-candidate-published' if ready else 'verified-r51-raw-published-code-objects-ready-for-connector',
                           before=before, after=observed, codeObjects=code_objects,
                           candidateHandoff=candidate_handoff(), uploadCommit=os.environ['GITHUB_SHA'])
        print(json.dumps(receipt, sort_keys=True))
        if not args.verify_only and os.environ.get('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as out:
                out.write('## Verified R51 ciphertext publication\n\n')
                out.write('```json\n' + json.dumps(receipt, indent=2, sort_keys=True) + '\n```\n')


if __name__ == '__main__':
    main()
