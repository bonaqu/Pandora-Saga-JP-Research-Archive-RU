"""Retain hash-addressed direct captures or static presentations as CMS only.

These packages have no GitHub Actions run ID. Source bytes and derived artwork
remain distinct kinds, and existing cloud-source packages are unchanged.
"""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from seal_wayback import ALGORITHM, PIN, fingerprint, unseal as unseal_cms

KINDS = {'direct-archive-recovery', 'static-flash-presentation', 'localized-official-image-presentation', 'localized-official-header-presentation'}
CHUNK = 256 * 1024
MAX_TOTAL = 192 * 1024 * 1024
SHA = re.compile(r'[0-9a-f]{64}')
OID = bytes.fromhex('060b2a864886f70d0109100117')
FIELDS = {'version', 'storage', 'kind', 'sourceSha256', 'algorithm',
          'recipientSha256', 'ciphertextSha256', 'ciphertextBytes', 'zipSha256', 'parts'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def validate(folder):
    """Verify the complete encrypted inventory before any private-key use."""
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError('Expected a direct-source bundle directory')
    manifest_path = folder / 'manifest.json'
    if manifest_path.is_symlink() or not manifest_path.is_file() or manifest_path.stat().st_size > 1024 * 1024:
        raise ValueError('Invalid direct-source manifest file')
    m = json.loads(manifest_path.read_text(encoding='utf-8'))
    if (set(m) != FIELDS or m['version'] != 1 or
            m['storage'] != 'authenticated-encrypted-direct-source' or m['kind'] not in KINDS or
            m['algorithm'] != ALGORITHM or m['recipientSha256'] != PIN or
            any(not isinstance(m[k], str) or not SHA.fullmatch(m[k]) for k in
                ('sourceSha256', 'zipSha256', 'ciphertextSha256')) or
            m['zipSha256'] != m['sourceSha256'] or
            type(m['ciphertextBytes']) is not int or not 1 <= m['ciphertextBytes'] <= MAX_TOTAL):
        raise ValueError('Invalid direct-source identity or encryption metadata')
    parts = m['parts']
    if not isinstance(parts, list) or not 1 <= len(parts) <= MAX_TOTAL // CHUNK:
        raise ValueError('Invalid direct-source part count')
    digest = hashlib.sha256()
    size = 0
    names = {'manifest.json'}
    for i, row in enumerate(parts):
        name = f'package.cms.part{i:04d}'
        if (not isinstance(row, dict) or set(row) != {'file', 'bytes', 'sha256'} or
                row['file'] != name or type(row['bytes']) is not int or
                not 1 <= row['bytes'] <= CHUNK or (i < len(parts) - 1 and row['bytes'] != CHUNK)):
            raise ValueError('Invalid direct-source part metadata')
        p = folder / name
        if p.is_symlink() or not p.is_file() or p.stat().st_size != row['bytes']:
            raise ValueError('Missing or unsafe direct-source part')
        data = p.read_bytes()
        if sha(data) != row['sha256']:
            raise ValueError('Direct-source part checksum mismatch')
        if i == 0 and (not data.startswith(b'\x30') or OID not in data[:32]):
            raise ValueError('Expected a CMS authenticated envelope')
        digest.update(data)
        size += len(data)
        names.add(name)
    if (names != {p.name for p in folder.iterdir()} or size != m['ciphertextBytes'] or
            digest.hexdigest() != m['ciphertextSha256']):
        raise ValueError('Direct-source inventory or ciphertext checksum mismatch')
    return m


def seal(source, cert, output, kind):
    if kind not in KINDS or fingerprint(cert) != PIN:
        raise ValueError('Unexpected source kind or recipient')
    if output.exists() or not 0 < source.stat().st_size <= MAX_TOTAL - 8192:
        raise ValueError('Use a new bundle directory and a bounded source ZIP')
    with ZipFile(source) as z:
        if z.testzip() is not None or len(z.namelist()) != len(set(z.namelist())):
            raise ValueError('Invalid source ZIP')
    source_sha = sha(source.read_bytes())
    output.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory() as td:
        cms = Path(td) / 'source.cms'
        subprocess.run(['openssl', 'cms', '-encrypt', '-binary', '-aes-256-gcm',
                        '-in', str(source), '-outform', 'DER', '-out', str(cms),
                        '-recip', str(cert), '-keyopt', 'rsa_padding_mode:oaep',
                        '-keyopt', 'rsa_oaep_md:sha256'], check=True)
        data = cms.read_bytes()
        parts = []
        for i, offset in enumerate(range(0, len(data), CHUNK)):
            part = data[offset:offset + CHUNK]
            name = f'package.cms.part{i:04d}'
            (output / name).write_bytes(part)
            parts.append({'file': name, 'bytes': len(part), 'sha256': sha(part)})
        manifest = {'version': 1, 'storage': 'authenticated-encrypted-direct-source',
                    'kind': kind, 'sourceSha256': source_sha, 'zipSha256': source_sha,
                    'algorithm': ALGORITHM, 'recipientSha256': PIN,
                    'ciphertextSha256': sha(data), 'ciphertextBytes': len(data), 'parts': parts}
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return validate(output)


def restore(folder, cert, key, output):
    validate(folder)
    unseal_cms(folder, cert, key, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    create = sub.add_parser('seal')
    for field in ('source', 'cert', 'output'):
        create.add_argument('--' + field, type=Path, required=True)
    create.add_argument('--kind', choices=sorted(KINDS), required=True)
    check = sub.add_parser('verify')
    check.add_argument('--folder', type=Path, required=True)
    decrypt = sub.add_parser('restore')
    for field in ('folder', 'cert', 'key', 'output'):
        decrypt.add_argument('--' + field, type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'seal':
        result = seal(args.source, args.cert, args.output, args.kind)
    elif args.command == 'verify':
        result = validate(args.folder)
    else:
        restore(args.folder, args.cert, args.key, args.output)
        result = validate(args.folder)
    print(json.dumps({k: result[k] for k in ('kind', 'sourceSha256', 'ciphertextBytes')}))


if __name__ == '__main__':
    main()
