"""Check reviewed image labels against pinned game terminology, not OCR guesses.

A successful check proves the declared translation and protected regions only;
manual inspection of rendered pixels, type, effects and completeness is required.
"""
import unicodedata

REMAKE_PINS = {
    'localization/game-terms.ru.json': '4523c5ea0bc1a93e3801054c6d040c0775068a6e',
    'localization/approved-translations.v1.json': 'fe7db487424b9a1453c614df6b9610c0d6bb4ad5',
}
# Exact labels; prose and unrelated words are never globally replaced.
REMAKE_LABELS = {
    '体力': ('calculator.text.10', 'ВЫН', 'Выносливость'),
    '筋力': ('calculator.text.11', 'СИЛ', 'Сила'),
    '敏捷': ('calculator.text.12', 'ПРВ', 'Проворство', 'Проворность'),
    '器用': ('calculator.text.13', 'ЛВК', 'Ловкость'),
    '霊感': ('calculator.text.14', 'СД', 'Сила духа'),
    '知性': ('calculator.text.15', 'ИНТ', 'Интеллект'),
    '命中': ('calculator.status.15', 'Точность'),
    '回避': ('calculator.status.19', 'Уклонение'),
    '防御力': ('calculator.status.9', 'Защита'),
    'アコライト': ('job.14', 'Адепт'),
    'ウォーリア': ('job.0', 'Воин'),
    'スカウト': ('job.7', 'Следопыт'),
    'メイジ': ('job.21', 'Маг'),
    'ドワーフ': ('race.2', 'Дворф'),
}
# The resistance-column heading supplies the context for the short element names.
CONTEXT_LABELS = {
    'アコライトの道': ('Путь адепта',),
    'Acolyte': ('Адепт',), 'Warrior': ('Воин',), 'Scout': ('Следопыт',),
    'Mage': ('Маг',), 'Dwarf': ('Дворф',),
    '攻撃力': ('Атака', 'АТК'), '火炎': ('Огонь',), '炎': ('Огонь',),
    '冷気': ('Лёд',), '氷': ('Лёд',), '電撃': ('Молния',), '雷': ('Молния',),
    '毒': ('Яд',), '魅了': ('Чары',), '光': ('Свет',), '闇': ('Тьма',),
    'マゴット': ('Слизень',), 'ブロウフライ': ('Зелёная муха',),
    'ニッピーラット': ('Зубастый тушканчик',), 'ビットヴァイパー': ('Голубая змея',),
    'レックスナチュラリス': ('Природное восстановление',),
    'キャリオンクローラー': ('Гигантский слизень',),
    'マゴット 28のダメージ！': ('Слизень: 28 урона!', 'Слизень: 28 ед. урона!'),
}

def normalized(value):
    return ' '.join(unicodedata.normalize('NFC', value).split()).casefold()

LABELS = {normalized(k): v[1:] for k, v in REMAKE_LABELS.items()}
LABELS.update({normalized(k): v for k, v in CONTEXT_LABELS.items()})

# Exact source image identity, exact reviewed source labels and text-only masks.
# Numeric fields, character artwork, and frames lie outside these masks.
STATUS_SOURCE = '6e34431e9b9a1be8a612dace95eff7c447d1510f8fb0a3c20e1ad3bcb4e19be8'
ADEPT_SOURCE = '5ec4e276cd6bdff730c8e34d93a26ba1c0038ccd85355a5eabe341d6098a5a5a'
STATUS_REGIONS = (
    ('キャラクタ', 'Персонаж', (19,12,88,28)),
    ('技能', 'Умения', (101,12,166,28)),
    ('プロフィール', 'Профиль', (187,12,252,28)),
    ('ステータスポイント', 'Очки характеристик', (18,41,105,58)),
    ('取消', 'Отмена', (261,41,299,58)),
    ('確定', 'Принять', (308,41,349,58)),
    ('能力値', 'Характеристики', (20,69,126,85)),
    ('戦闘力', 'Боевые параметры', (135,69,236,85)),
    ('抵抗値', 'Сопротивления', (249,69,352,85)),
    ('体力', 'ВЫН', (18,94,45,111)), ('筋力', 'СИЛ', (18,135,45,152)),
    ('敏捷', 'ПРВ', (18,176,45,193)), ('器用', 'ЛВК', (18,217,45,234)),
    ('攻撃力', 'Атака', (138,94,190,110)), ('防御力', 'Защита', (138,129,190,144)),
    ('命中', 'Точность', (138,165,191,179)), ('回避', 'Уклонение', (138,200,191,214)),
    ('EXP', 'Опыт', (138,235,188,249)),
    ('火炎', 'Огонь', (251,94,317,110)), ('冷気', 'Лёд', (251,129,317,144)),
    ('電撃', 'Молния', (251,165,317,179)), ('毒', 'Яд', (251,200,317,214)),
    ('魅了', 'Чары', (251,235,317,249)),
    ('P', 'о.', (84,113,94,127)), ('P', 'о.', (84,154,94,168)),
    ('P', 'о.', (84,195,94,209)), ('P', 'о.', (84,236,94,250)),
)
PINNED_REGIONS = {STATUS_SOURCE: STATUS_REGIONS,
                  ADEPT_SOURCE: (('アコライトの道','Путь адепта',(68,8,234,37)),)}

def source_text(row):
    return row['ja'] if 'ja' in row else row['source']


def validate_image_terms(item):
    """Reject incorrect known labels; preserve exact sensitive screenshot masks."""
    translations = item['translations']
    count = 0
    for t in translations:
        src = source_text(t)
        accepted = LABELS.get(normalized(src))
        if accepted is None:
            continue
        if normalized(t['ru']) not in {normalized(x) for x in accepted}:
            raise ValueError('Incorrect official game image term: ' + src + ' -> ' + t['ru'])
        count += 1
    expected = PINNED_REGIONS.get(item['original']['sha256'])
    if expected is not None:
        actual = []
        for t in translations:
            region = tuple(item['allowedTextRectangles'][t['rectangle']])
            actual.append((normalized(source_text(t)), normalized(t['ru']), region))
        want = [(normalized(src), normalized(ru), bounds) for src, ru, bounds in expected]
        if sorted(actual) != sorted(want):
            raise ValueError('Pinned official screenshot labels or text masks changed')
    return {'knownLabels': count, 'pinnedImage': expected is not None}
