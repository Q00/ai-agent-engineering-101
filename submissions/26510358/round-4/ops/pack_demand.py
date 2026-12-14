"""Match a buyer's pack specification to the named market SKU before counting demand."""
import re


SIZE = re.compile(r'(\d+(?:\.\d+)?|한|두)\s*(kg|ml|g|l|개입|팩입|병입|롤입|팩|개|병|입|구|롤|매|티백|t)(?![a-z])', re.I)
MULTIPLIER = re.compile(r'[x×*]\s*(\d+)(?![\d.])', re.I)
SMALL = re.compile(r'소포장|소량|작은\s*(?:묶음|포장|규격)|낱개|단품')
SINGLE = re.compile(r'낱개|단품')
BULK = re.compile(r'대용량|대포장|대량')
REJECT = re.compile(r'\s*(?:짜리|묶음|포장|같은\s*대용량)?\s*(?:은|는|이|가|을|를)?\s*'
                    r'(?:말고|아닌|아니|제외|빼|필요\s*없|원하지\s*않|사지\s*않|안\s*(?:사|살))')
CLAUSE_END = re.compile(r'[?!;。\n]|(?<!\d)\.|\.(?!\d)|,(?!\d)')
JOIN = re.compile(r'(?:이랑|랑|하고|이나|나|그리고|및|와|과)\s+')
KEYS = ["계란", "두부", "취나물", "시금치", "김치", "우유", "콩나물", "쌀", "돼지고기", "삼겹살", "고등어", "커피", "생수", "과일", "빵"]
MISS_WORDS = KEYS + ["세제", "휴지", "라면", "원두", "귤", "감귤", "부추", "쌈채소", "가자미", "요거트", "된장", "현미", "치약", "샴푸", "둥굴레차"]
FALSE_MATCHES = {
    "세제": ("입냄세제", "냄새제거", "금연사탕", "캔디"),
}


def word_matches(word, name):
    """True when `word` appears in `name` without matching a known false substring (e.g. '세제' in '입냄세제거')."""
    if not word or not isinstance(name, str) or word not in name:
        return False
    return not any(bad in name for bad in FALSE_MATCHES.get(word, ()))


def item_phrases(text, words):
    """Keep modifiers with their item, including a modifier before the noun."""
    mentions = re.compile('|'.join(map(re.escape, sorted(set(words), key=len, reverse=True))))
    out = {}
    previous = None
    for clause in CLAUSE_END.split(text):
        hits = list(mentions.finditer(clause))
        if not hits and previous and (SIZE.search(clause) or SMALL.search(clause) or BULK.search(clause)):
            out[previous].append(clause)
        if hits:
            previous = hits[-1][0] if len({m[0] for m in hits}) == 1 else None
        start = 0
        for i, hit in enumerate(hits):
            if i + 1 < len(hits):
                gap = clause[hit.end():hits[i+1].start()]
                join = list(JOIN.finditer(gap))
                end = hit.end() + join[-1].end() if join else hits[i+1].start()
            else:
                end = len(clause)
            out.setdefault(hit[0], []).append(clause[start:end])
            start = end
    return {w: ' '.join(parts) for w, parts in out.items()}


def _sizes(text):
    for m in SIZE.finditer(text):
        qty, unit = m.groups()
        number = float({'한': '1', '두': '2'}.get(qty, qty))
        unit = unit.lower()
        if unit in ('kg', 'l'):
            number *= 1000
            unit = 'g' if unit == 'kg' else 'ml'
        elif unit == '티백':
            unit = 't'
        elif unit in ('개입', '팩입', '병입', '롤입', '개', '팩', '병', '입'):
            unit = 'count'
        yield (number, unit), m.end()
    for m in MULTIPLIER.finditer(text):
        yield (float(m[1]), 'count'), m.end()


def specifies_pack(phrase):
    return bool(SIZE.search(phrase) or MULTIPLIER.search(phrase) or SMALL.search(phrase) or BULK.search(phrase))


def requests_pack(phrase):
    """A positive size or pack request can justify a single trial."""
    ends = [end for _, end in _sizes(phrase)]
    ends.extend(m.end() for pattern in (SMALL, BULK) for m in pattern.finditer(phrase))
    return any(not REJECT.match(phrase[end:]) for end in ends)


def resolve_previous_pack(text, history):
    """Expand an explicit reference to one earlier pack in the same buyer conversation."""
    ref = re.search(r"(?:지난번|아까|이전|방금)(?:에|의)?\s*(?:찾던\s*|문의한\s*)?(?:규격|용량|포장|중량)", text)
    if not ref or specifies_pack(text) or REJECT.match(text[ref.end():]) or re.search(r"대신|상관\s*없|다른\s*(?:규격|용량|포장)", text):
        return text
    items = item_phrases(text, MISS_WORDS)
    if len(items) != 1:
        return text
    word = next(iter(items))
    for row in reversed(history):
        earlier = row.get("them") or (row.get("text") if row.get("role") == "user" else None)
        if not isinstance(earlier, str):
            continue
        phrase = item_phrases(earlier, MISS_WORDS).get(word)
        if not phrase or (not specifies_pack(phrase) and re.search(r"(?:지난번|아까|이전|방금).{0,8}(?:규격|포장|용량|중량)", phrase)):
            continue
        sizes = list(SIZE.finditer(phrase))
        if len(sizes) == 1 and not (REJECT.search(phrase) or SMALL.search(phrase) or BULK.search(phrase)
                                    or MULTIPLIER.search(phrase) or re.search(r"이상|이하|미만|초과|부터|까지|이내|안팎|취소|이미\s*샀", phrase)):
            return text.replace(word, word + " " + sizes[0][0], 1)
        break
    return text


def pack_fits(phrase, name):
    sizes = {size for size, _ in _sizes(name)}
    counts = {n for n, unit in sizes if unit == 'count'}
    single = counts == {1} or (not counts and SINGLE.search(name))
    if single:
        sizes.add((1, 'count'))
    small = single or (not counts and SMALL.search(name) and not BULK.search(name))
    for bulk in BULK.finditer(phrase):
        if REJECT.match(phrase[bulk.end():]):
            if not small:
                return False
        elif not (BULK.search(name) or any(n > 1 for n in counts)):
            return False
    for size, end in _sizes(phrase):
        if REJECT.match(phrase[end:]):
            # An unlabelled pack cannot prove that it meets an exclusion.
            if not any(unit == size[1] for _, unit in sizes) or size in sizes:
                return False
        elif size not in sizes:
            return False
    for m in SMALL.finditer(phrase):
        if REJECT.match(phrase[m.end():]):
            if small:
                return False
        elif not small or (SINGLE.fullmatch(m[0]) and not single
                           and not re.search(r'묶음이나\s*낱개|낱개나\s*작은\s*묶음', phrase)):
            return False
    return True
