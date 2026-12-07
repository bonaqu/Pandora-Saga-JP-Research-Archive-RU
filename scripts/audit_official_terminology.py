"""Offline audit of known rejected Russian game-name variants; never rewrites HTML."""
import argparse
import json
import re
from pathlib import Path
from zipfile import ZipFile

from bs4 import BeautifulSoup

# Candidate patterns, not an instruction to replace unrelated monsters or words.
# Generic «личинка» is intentionally excluded: other source names can be distinct.
REJECTED = {
    'slug': r'\bопарыш\w*\b',
    'green_fly': r'\bмясн\w*\s+мух\w*\b',
    'jerboa': r'\b(?:(?:проворн|шуст)\w*\s+крыс\w*|ниппи[-\s]крыс\w*)\b',
    'blue_snake': r'\b(?:бит[-\s]вайпер\w*|мал\w*\s+гадюк\w*|ямкоголов\w*\s+зме\w*)\b',
    'natural_recovery': r'\bлекс\s+натуралис\b',
    'giant_slug': r'\bкаррион[-\s]кроулер\w*\b',
}
PATTERNS = {name: re.compile(value, re.I) for name, value in REJECTED.items()}
ATTRS = ('title', 'alt', 'aria-label', 'placeholder', 'label')


def audit(review_path):
    # Use the same complete page-inventory / hash check as the reader sealer.
    from publish_reader_release import review_zip_metadata
    path = Path(review_path)
    metadata = review_zip_metadata(path.read_bytes())
    rows = []
    count = 0
    with ZipFile(path) as archive:
        manifest = json.loads(archive.read('review-manifest.json'))
        for p in manifest['pages']:
            if p['scope'] != 'pandorasaga.com/' or p['status'] != 'translated':
                continue
            count += 1
            soup = BeautifulSoup(archive.read(p['path']), 'html.parser')
            for tag in soup.select('script,style,[data-archive-credit="true"]'):
                if tag.parent is not None:
                    tag.decompose()
            body = soup.body or soup
            strings = [' '.join(body.stripped_strings)]
            # Include UI labels, not arbitrary source URLs or code.
            strings.extend(str(tag[attr]) for tag in soup.find_all(True)
                           for attr in ATTRS if tag.has_attr(attr))
            strings.extend(str(tag['value']) for tag in soup.select('input[type=button][value],input[type=submit][value],input[type=reset][value]'))
            for name, pattern in PATTERNS.items():
                occurrences = sum(len(pattern.findall(text)) for text in strings)
                if occurrences:
                    rows.append({'pageId': Path(p['path']).stem, 'capture': p.get('capture', ''),
                                 'rule': name, 'occurrences': occurrences})
    return {'version': 1, 'status': 'manual-review-required' if rows else 'no-known-rejected-variants-found',
            'reviewSha256': metadata['zipSha256'], 'officialTranslatedPagesChecked': count,
            'suspectOccurrences': sum(r['occurrences'] for r in rows),
            'suspectPages': len({r['pageId'] for r in rows}), 'rows': rows,
            'limitations': 'Text and selected attributes only; not image text, not all game vocabulary. Candidates require source-context review.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('review', type=Path)
    parser.add_argument('--require-clean', action='store_true', help='Fail if any candidate remains; review its context before sealing.')
    args = parser.parse_args()
    result = audit(args.review)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.require_clean and result['rows']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
