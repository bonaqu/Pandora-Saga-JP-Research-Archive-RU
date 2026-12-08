"""Apply five reviewed support-label corrections to four exact legacy packets.

Each exception binds the page, raw capture, complete canonical packet and node
identity. Unmatched packets are returned untouched. Original packet objects and
the retained legacy ZIP are never modified; ordinary strict source rebase and
DOM validation still run after this narrow editorial correction.
"""
from copy import deepcopy
import hashlib
import json
from import_common import JP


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


# Owner-approved game vocabulary, 2026-12-07. Use canonical singular names
# for standalone labels; inflect according to context in prose.
# Similar but distinct monster names (e.g. メガロマゴット, シャグラット) and
# prefixed skill names are not automatically replaced.
OWNER_GAME_TERMS = {
    "マゴット": "Слизень",
    "ブロウフライ": "Зелёная муха",
    "ニッピーラット": "Зубастый тушканчик",
    "ビットヴァイパー": "Голубая змея",
    "レックスナチュラリス": "Природное восстановление",
    "キャリオンクローラー": "Гигантский слизень",
    "ドワーフ": "Дворф"
}

# Source term, old Russian span, approved inflected span. Each edit also
# requires the exact full packet digest, page, raw capture, edition and node.
OWNER_TERM_EDITS = {
    "slug_obl": ("マゴット", "с опарышами", "со слизнями"),
    "slug_pl": ("マゴット", "опарыши", "слизни"),
    "fly_obl": ("ブロウフライ", "мясными мухами", "зелёными мухами"),
    "fly_pl": ("ブロウフライ", "Мясные мухи", "Зелёные мухи"),
    "slug_gloss": ("マゴット", "опарыши (マゴット)", "слизни"),
    "fly_gloss": ("ブロウフライ", "мясные мухи (ブロウフライ)", "зелёные мухи"),
    "slug_diary_acc": ("マゴット", "личинку", "слизня"),
    "slug_diary_nom": ("マゴット", "Личинка изящно уклонилась", "Слизень изящно уклонился"),
    "jerboa_nippy": ("ニッピーラット", "ниппи-крыс", "зубастых тушканчиков"),
    "jerboa_agile": ("ニッピーラット", "проворных крыс", "зубастых тушканчиков"),
    "jerboa_gloss": ("ニッピーラット", "шустрых крыс (ニッピーラット — перевод названия)", "зубастых тушканчиков"),
    "snake_prep": ("ビットヴァイパー", "бит-вайперах", "голубых змеях"),
    "snake_acc": ("ビットヴァイパー", "малых гадюк", "голубых змей"),
    "snake_gloss": ("ビットヴァイパー", "бит-вайперы (ビットヴァイパー)", "голубые змеи"),
    "snake_gloss2": ("ビットヴァイパー", "гадюки (ビットヴァイパー — предварительное название)", "голубые змеи"),
    "snake_legacy": ("ビットヴァイパー", "ямкоголовые змеи", "голубые змеи"),
    "remake_accuracy": ("命中", "меткость", "точность"),
    "remake_ice_genitive": ("冷気", "холода", "льда"),
    "remake_ice_dative": ("冷気", "холоду", "льду"),
    # Only the following sentence in this exact legacy packet uses the ピット
    # spelling for the same opponent. Do not add a global alias for that term.
    "snake_legacy_genitive": ("ピットヴァイパー", "ямкоголовой змеи", "голубой змеи"),
    "nature_title": ("レックスナチュラリス", "Лекс натуралис", "Природное восстановление"),
    "nature_case": ("レックスナチュラリス", "Природного восстановления", "Природное восстановление"),
    "giant_slug": ("キャリオンクローラー", "каррион-кроулеров (キャリオンクローラー)", "гигантских слизней"),
}

OWNER_TERM_PINS = {
    "6af7d94fca0728ee4408e841": {
        "raw": "efe8abe2b51b0aecce6030e71a2ff89eeaedb4ebe4afae89312fdd4924a513d7",
        "packet": "cad1e04b2b9278fb0c4998536e0cec8282654ceeeebd3ca9ffc0b569eace5c12",
        "label": "editorial/batch-local-0ab3144d61c2e6f833a33f8544187cf1ddc5c0acad75fa900a53b1ec9befdf69-official-latest30",
        "edits": {3: ("remake_accuracy",), 143: ("remake_accuracy",)},
    },
    "7a3d6d99a62480490c1215ea": {
        "raw": "89d73d997974ac6c8d177d9024b9267124d09aeae16526f3a6eaaf4fd131e49c",
        "packet": "00dfc5e028f625dfa7a2777717a9c75692d6d4d01d8e7e98d9b3a3cadff2f909",
        "label": "editorial/batch-local-3765eafd101412a2d3e7cfa354e3de722f6178fe63ffb965e28a29aad6a9cefa-official-batch2",
        "edits": {52: ("remake_ice_genitive",)},
    },
    "c2b4b882323cd50153405be9": {
        "raw": "3f551f53e5f6be9311f6e9df47052169eea9bc8d4536a04e493a85c96fa13e22",
        "packet": "052ead374ca92352b75c994bf11bc89a5263a62d739fc4a92259eb297f3d8055",
        "label": "editorial/batch-local-3765eafd101412a2d3e7cfa354e3de722f6178fe63ffb965e28a29aad6a9cefa-official-batch2",
        "edits": {155: ("remake_ice_dative",), 157: ("remake_ice_dative",), 158: ("remake_ice_genitive",), 222: ("remake_ice_dative",)},
    },
    "40258bf0323bc4803c27231a": {
        "raw": "0d4e1692f66576d39df826d711eec48f4686328ac8b6b566d9a88797b4a90c0e",
        "packet": "f9304ad40787812d2935cecb1727b1882fa5ca66278b5abab5f380503cf45b2a",
        "label": "editorial/batch-46445807009-portal-and-blog",
        "edits": {11: ("slug_obl", "fly_obl"), 13: ("slug_pl",), 61: ("snake_prep",), 77: ("jerboa_nippy",)},
    },
    "c0c7cc24833817b0ee73c521": {
        "raw": "0d4e1692f66576d39df826d711eec48f4686328ac8b6b566d9a88797b4a90c0e",
        "packet": "f9304ad40787812d2935cecb1727b1882fa5ca66278b5abab5f380503cf45b2a",
        "label": "editorial/batch-46445807009-portal-and-blog",
        "edits": {11: ("slug_obl", "fly_obl"), 13: ("slug_pl",), 61: ("snake_prep",), 77: ("jerboa_nippy",)},
    },
    "24b5bdff79329afc5a9b0140": {
        "raw": "c85911601f849347de8c770dbcc7e50ac586c31a7bd5539a17372cf2f9c30de9",
        "packet": "df019eb378408ee645c385ca6cb9cfd0539517783fd804a639bd58c8ef89386c",
        "label": "editorial/batch-46471243000-portal-and-blogs",
        "edits": {11: ("slug_obl", "fly_obl"), 50: ("jerboa_agile",), 73: ("snake_acc",), 97: ("nature_title",)},
    },
    "e3a9080ff495d095f1d568c0": {
        "raw": "76b6c871dccad4898683e92b56a71c2558d89d9032be8e649497d4dfc26ca4f3",
        "packet": "d6eb3012797807ebddcbfd394118e0d9500bb167c883ccd40e7275b959b69651",
        "label": "editorial/batch-46773773007-official-six",
        "edits": {109: ("slug_diary_acc",), 110: ("slug_diary_nom",), 112: ("slug_diary_acc",), 115: ("slug_diary_acc",)},
    },
    "83639e7cf5a2a8fa9600cc07": {
        "raw": "10d7d4fd4dce08d1f357fecc812315e0ea69bc885b65859de631f4b32786d140",
        "packet": "0c852eba9dc92309a17819cc83c15f037cd1db64d6aa2641308f3ef9f2c42787",
        "label": "editorial/batch-46879065221-official-four",
        "edits": {116: ("nature_title",)},
    },
    "2de01e930d45aba21a478b7f": {
        "raw": "aa94bb7a0deb098dc4f1546a46bcfdc7d7efbf2274674da9c5c95c481898a560",
        "packet": "63b66fcfd2cbaabe813617e929710d5a18a971fe799228dca2fea0453f1a6f89",
        "label": "editorial/batch-47574986151-complete-r45",
        "edits": {12: ("slug_gloss", "fly_gloss"), 49: ("snake_gloss",), 68: ("giant_slug",)},
    },
    "74a58227cde91d18854fefe3": {
        "raw": "87db3ed6bc218d134ba2bd0753f7ea5a5237adce6088ee0d24de11686a283782",
        "packet": "3cfe462ecba37b3650d8e9b3e5d6c6dcd0f422ca9e9a2695fee1343a03414c57",
        "label": "editorial/batch-local-641b156d832ff458bfed8568beb0c021b332f97cbf1ebda8246970114915e322-complete-r49",
        "edits": {9: ("slug_pl",), 11: ("slug_pl",), 85: ("snake_gloss2",), 100: ("jerboa_gloss",)},
    },
    "1367565b727d41a64e47f457": {
        "raw": "a4e3d1f8fa2c3d986179375e7210a454b1b3dbdd18afb4c510f7242383b6df44",
        "packet": "f320b7bc1a555c08b583658c25b9e3d11dea0584512a44c8abcad41a78ab27dc",
        "label": "legacy",
        "edits": {12: ("slug_obl", "fly_obl"), 14: ("slug_pl",), 15: ("fly_pl",), 44: ("snake_legacy",), 45: ("snake_legacy_genitive",), 70: ("jerboa_agile",)},
    },
    "fd50c509a045ae460115da93": {
        "raw": "c85911601f849347de8c770dbcc7e50ac586c31a7bd5539a17372cf2f9c30de9",
        "packet": "bc33705b2e44d6301784eef8ad53d1bd49cf674a0e4303f1bd621b30590a3e42",
        "label": "legacy",
        "edits": {11: ("slug_obl", "fly_obl"), 50: ("jerboa_agile",), 73: ("snake_acc",), 97: ("nature_case",)},
    },
}


def correct_reviewed_owner_terms(old, *, page_id, raw_sha256, label):
    """Apply reviewed corrections to a copy; never rewrite original archives.

    Unexpected contents at a pinned edition fail closed. Unrelated editions
    and raw captures are not changed. The caller still performs strict DOM
    rebasing and application after this step.
    """
    evidence = OWNER_TERM_PINS.get(page_id)
    if not evidence or raw_sha256 != evidence['raw'] or label != evidence['label']:
        return old
    if canonical_packet_sha256(old) != evidence['packet']:
        raise ValueError('Owner terminology packet identity changed: ' + page_id)
    corrected = deepcopy(old)
    for i, edits in evidence['edits'].items():
        entry = corrected['entries'][i]
        if (type(entry.get('id')) is not int or
                (entry.get('id'), entry.get('kind'), entry.get('attribute')) != (i, 'text', None)):
            raise ValueError('Owner terminology node identity changed: ' + page_id)
        ru = entry['ru']
        for rule in edits:
            source, before, after = OWNER_TERM_EDITS[rule]
            if source not in entry['source'] or ru.count(before) != 1:
                raise ValueError('Owner terminology source or text changed: ' + page_id)
            ru = ru.replace(before, after, 1)
        entry['ru'] = ru
        # Japanese glosses are removed when the exact game name is known.
        # Preserve any independently retained Japanese identifier in the node.
        if not JP.search(ru):
            entry.pop('retainJapanese', None)
    return corrected
