"""Apply five reviewed support-label corrections to four exact legacy packets.

Each exception binds the page, raw capture, complete canonical packet and node
identity. Unmatched packets are returned untouched. Original packet objects and
the retained legacy ZIP are never modified; ordinary strict source rebase and
DOM validation still run after this narrow editorial correction.
"""
from copy import deepcopy
import hashlib
import json


# The packet digest includes every source, Russian value and metadata field,
# using UTF-8 JSON with sorted keys, compact separators and no non-finite values.
# Entry IDs below are ordered translation-packet IDs, not HTML text-node indices.
REVIEWED_SUPPORT_LABELS = {
    '9fab2b5fc228d69f48ea05d3': {
        'rawSha256': 'ec53c2e94734c5d163e54ad6447ee53f3a64bee68934dac2e9e6d700004cdc59',
        'packetSha256': '228271d2c94fcabfc818fedbebf475be5fbf6a010145ad410bd9c936c8e3340b',
        'entryIds': (26,),
    },
    'ee936ee99db67e2916b8dcab': {
        'rawSha256': 'eaf9c5dc77702d6670daa8b011ad91fd50af0a4913d6ec42a2ef5207e1b9bd3b',
        'packetSha256': '4023231f886057466c6c6c7c8a1ef2f8d5df2756aa630e8e51c9291867fdbae9',
        'entryIds': (4,),
    },
    'b3a96e118c17016d80cf39f3': {
        'rawSha256': 'db8bc12491fb57ce1f13a924899e351d375d6775d92f38ba4c70303ae8439779',
        'packetSha256': '3ab439dd8019770a4f56b48290a2f34bd15c3b71b134190af37d719b56567535',
        'entryIds': (4,),
    },
    '4aa5424724ec8a666c807414': {
        'rawSha256': 'b3938a5b489c33a6559388c9e3d6c179c6718e1c2c1179e80677113540186d52',
        'packetSha256': '322e6dd3f253ca81d77cee43d8d7ec890702493e580a95524877d9584fe928b4',
        'entryIds': (3, 104),
    },
}


def canonical_packet_sha256(pack):
    data = json.dumps(pack, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')
    return hashlib.sha256(data).hexdigest()


def correct_reviewed_legacy_packet(old, *, page_id, raw_sha256, label):
    """Return a corrected copy only for the complete, reviewed legacy binding."""
    evidence = REVIEWED_SUPPORT_LABELS.get(page_id)
    if label != 'legacy' or not evidence or raw_sha256 != evidence['rawSha256']:
        return old
    try:
        if canonical_packet_sha256(old) != evidence['packetSha256']:
            return old
    except (TypeError, ValueError, UnicodeEncodeError):
        return old
    entries = old.get('entries') if isinstance(old, dict) else None
    if not isinstance(entries, list):
        return old
    for entry_id in evidence['entryIds']:
        if not 0 <= entry_id < len(entries):
            return old
        entry = entries[entry_id]
        if (not isinstance(entry, dict) or type(entry.get('id')) is not int or
            (entry.get('id'), entry.get('kind'), entry.get('attribute'),
             entry.get('source'), entry.get('ru')) !=
                (entry_id, 'text', None, 'サポート', 'кролля')):
            return old
    corrected = deepcopy(old)
    for entry_id in evidence['entryIds']:
        corrected['entries'][entry_id]['ru'] = 'Поддержка'
    return corrected
