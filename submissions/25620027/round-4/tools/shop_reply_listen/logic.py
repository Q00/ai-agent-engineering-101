"""125 answer every asked item, 126 tie a recommendation to this request.

Runs after the whole reply is built. It only edits result['reply']: appends lines, replaces a
content-free dead-end sentence, or drops a recommendation line that is not tied to this request.
It never touches data, state, checkouts or holds. Any error returns the reply unchanged."""
import json
import re
import runpy
import time
from pathlib import Path

MARK_125 = 'reply-coverage-125.json'
MARK_126 = 'request-reco-126.json'
LOG = 'reply-listen-125-126.jsonl'
MAX_LINES = 4
MAX_REPLY = 470   # same budget the existing personal notice keeps (shop_reply_57)

# label, asked-in-text, product name, category (None = any), exclude in name, same-use group, parent
FAMILIES = (
    ('고등어', r'고등어', r'고등어', r'생선|해산물', r'통조림|캔', 'fish', '생선'),
    ('가자미', r'가자미', r'가자미', r'생선|해산물', None, 'fish', '생선'),
    ('조기', r'조기|굴비', r'조기|굴비', r'생선|해산물', None, 'fish', '생선'),
    ('갈치', r'갈치', r'갈치', r'생선|해산물', None, 'fish', '생선'),
    ('삼치', r'삼치', r'삼치', r'생선|해산물', None, 'fish', '생선'),
    ('꽁치', r'꽁치', r'꽁치', r'생선|해산물', r'통조림|캔', 'fish', '생선'),
    ('생선', r'생선', r'.', r'신선생선', None, 'fish', None),
    ('멸치', r'멸치', r'멸치', None, r'액젓|육수|다시', 'anchovy', None),
    ('계란', r'계란|달걀|유정란', r'계란|달걀|유정란', r'계란', None, 'egg', None),
    ('두부', r'두부', r'두부', None, r'두부\s*과자|유부', 'tofu', None),
    ('돼지고기', r'삼겹살|돼지고기|목살', r'삼겹|돼지|한돈|목살', r'육류', None, 'meat', '고기'),
    ('소고기', r'소고기|한우|쇠고기', r'소고기|한우|쇠고기|우육', r'육류', None, 'meat', '고기'),
    ('닭고기', r'닭고기|닭가슴살|닭다리|치킨', r'닭|치킨', r'육류|즉석', None, 'chicken', None),
    ('고기', r'(?<![가-힣])고기|육류', r'.', r'육류', None, 'meat', None),
    ('참치', r'참치|통조림', r'참치|통조림|캔', r'통조림', None, 'can', None),
    ('현미', r'현미(?:\s*쌀)?', r'현미', r'곡물', None, 'brown_rice', None),
    ('잡곡', r'(?:잡곡|혼합곡)(?:\s*쌀)?', r'잡곡|혼합\s*\d*\s*곡|오곡|흑미|귀리|보리|기장|수수', r'곡물', None, 'grain', None),
    ('새청무', r'새청무(?:\s*쌀)?', r'새청무', r'곡물', r'현미|잡곡|찹쌀', 'white_rice', '쌀'),
    ('백미', r'백미(?:\s*쌀)?', r'쌀|백미', r'곡물', r'현미|잡곡|혼합|오곡|흑미|찹쌀|귀리|보리|기장', 'white_rice', '쌀'),
    ('쌀', r'(?<![가-힣])쌀|햅쌀', r'쌀|백미|현미|잡곡', r'곡물', None, 'rice', None),
    ('김치', r'김치', r'김치', r'김치$', None, 'kimchi', None),
    ('나물', r'(?<!콩)나물', r'(?<!콩)나물', r'반찬', None, 'namul', None),
    ('쌈채소', r'쌈\s*채소|쌈\s*야채|상추', r'쌈채소|상추|쌈\s*모듬', r'야채', None, 'veg', '채소'),
    ('콩나물', r'콩나물', r'콩나물', r'야채', None, 'veg', '채소'),
    ('부추', r'부추', r'부추', r'야채', None, 'veg', '채소'),
    ('시금치', r'시금치', r'시금치', r'야채', None, 'veg', '채소'),
    ('채소', r'채소|야채', r'.', r'신선야채', None, 'veg', None),
    ('사과', r'사과(?![드합문])', r'사과', r'과일', r'주스|즙|식초', 'fruit', '과일'),
    ('과일', r'과일', r'.', r'신선과일', None, 'fruit', None),
    ('우유', r'(?<!두)우유', r'우유|멸균유', r'우유/두유', r'두유', 'milk', None),
    ('두유', r'두유', r'두유', r'우유/두유', None, 'milk', None),
    ('요거트', r'요거트|요구르트', r'요거트|요구르트', r'요거트', None, 'yogurt', None),
    ('커피', r'커피|카페라떼', r'커피|라떼', r'커피/차', None, 'coffee', None),
    ('차', r'둥굴레차|허브차|보리차|녹차|티백', r'차(?![가-힣])|티백', r'커피/차', r'커피|라떼', 'tea', None),
    ('생수', r'생수|샘물', r'생수|샘물', r'생수', None, 'water', None),
    ('라면', r'컵\s*라면|봉지\s*라면|사발\s*면|(?<![가-힣])라면', r'라면|사발면', r'식품', None, 'quick', None),
    ('국수', r'칼국수|국수|파스타|스파게티|메밀\s*소바|소바', r'국수|파스타|스파게티|소바', r'국수/파스타', None, 'quick', None),
    ('즉석식품', r'즉석\s*조리(?:\s*식품)?(?!\s*(?:생선|반찬))|즉석\s*(?:식품|밥|요리|국)|즉석밥|간편식|컵밥',
     r'즉석|컵밥|햇반|국밥|덮밥|볶음밥|죽', r'즉석조리', r'두부', 'quick', None),
    ('과자', r'과자|스낵', r'.', r'과자$', None, 'snack', None),
    ('견과', r'견과', r'견과', r'견과', None, 'nuts', None),
    ('빵', r'[가-힣]{0,4}빵|치아바타|베이글', r'빵|치아바타|베이글', r'베이커리|빵', None, 'bread', None),
    ('된장', r'된장(?!\s*(?:찌개|국))|고추장|찌개\s*양념', r'된장|고추장|찌개\s*양념|토장', r'장류|양념', None, 'paste', None),
    ('맥주', r'맥주(?!\s*효모)', r'맥주(?!\s*효모|\s*안주)', r'주류|음료', r'안주', 'liquor', None),
    ('냉장고', r'냉장고', r'냉장고', r'가전', r'정리|수납|트레이|탈취|자석|커버|매트|용기', 'fridge', None),
    ('TV', r'(?<![A-Za-z])TV|티비|텔레비전', r'(?<![A-Za-z])TV(?![A-Za-z])|텔레비전', r'가전|영상',
     r'거치|브라켓|리모컨|케이블|장식장', 'tv', None),
    ('세탁세제', r'세탁\s*세제|(?<![가-힣])세제', r'세탁\s*세제|(?<![가-힣])세제(?!거)', r'세탁|청소|세제', None, 'detergent', None),
    ('치약', r'치약', r'치약', r'구강', r'교정|세척|칫솔', 'toothpaste', None),
    ('휴지', r'휴지|화장지|두루마리', r'휴지|화장지|두루마리|\d+\s*롤', r'티슈|위생', None, 'tissue', None),
)
BY_LABEL = {row[0]: row for row in FAMILIES}
PARENT = {row[0]: row[6] for row in FAMILIES}

SENTENCE = re.compile(r'(?<=[.!?。\n])\s*')
ASK = re.compile(r'있(?:나|습|어|는지|을까|으면|다면|소)|없(?:나|을까|으면)|재고|찾|필요|가격|값|얼마|사고|살\s|사려|구매|주문|'
                 r'결제서|주세요|주시오|주시게|부탁|알려|확인|파나|파세|추천|궁금|되나|될까')
SUPPORT_CLAUSE = re.compile(r'환불(?!\s*(?:조건|기준|정책|규정|방법))|돌려|반품|미수령|중복\s*송금|이미\s*(?:보낸|보냈|결제|송금)|'
                            r'먼저\s*보낸|보낸\s*.{0,8}값|서명.{0,24}(?:불일치|거절|오류|실패|맞지\s*않)|정산|영수증|못\s*받|같은\s*문제')
REFUSAL = re.compile(r'사지\s*않|안\s*(?:사겠|살게|삽니다|사요|살래)|필요\s*없|결제하지\s*않|구매하지\s*않|됐(?:어요|습니다)|'
                     r'없다고\s*하셨|구매를?\s*보류|찾던\s*(?:상품|제품|것|게)(?:이|가|은|는)?\s*아니')
DROPPED = re.compile(r'\s*(?:은|는|도|이|가|을|를|만)?\s*(?:말고|제외|빼고|빼\s*주|없는\s*건\s*알|없다고\s*하셨|아니(?:라|고|에요)|샀)|'
                     r'\s*대안은?\s*괜찮|'
                     r'\s*(?:은|는|도)?\s*(?:재고\s*)?없으니\s*(?:괜찮|됐|필요\s*없)')
PROCEDURE = re.compile(r'(?:라고|이라고)\s*(?:하면|말하면|쓰면)|결제는?\s*어떻게|임박\s*할인')
QUALIFIED = re.compile(r'(?:조리(?:된|\s*완료|한)?|가공(?:된|한)?|익힌|구운|데워\s*먹을?|바로\s*먹는?)\s*(?:수\s*있는\s*)?$')
USE_CONTEXT = re.compile(r'\s*(?:이랑|랑|와|과|하고)?\s*(?:같이\s*|함께\s*)?(?:먹을|드실|곁들|넣을|마실|쓸)|'
                         r'\s*(?:찌개|국|무침|조림|구이|볶음|전골|탕|반찬)(?:에|용)?(?:\s|$)|\s*(?:에|으로)\s*넣|\s*(?:을|를)?\s*만들|'
                         r'\s*값이?\s*환불')
EITHER = re.compile(r'^\s*(?:\d+\s*(?:kg|g|구|개|팩|ml|l)\s*)?(?:이나|나|또는|혹은|아니면|or)\s*$', re.I)
SUPPORT_TURN = re.compile(r'환불(?!\s*(?:조건|기준|정책|규정|방법))|반품|미수령|중복\s*송금|정산\s*(?:거절|실패)|'
                          r'서명.{0,24}(?:불일치|거절|오류|실패|맞지\s*않)|결제.{0,10}(?:방법|어떻게|실패|거절|안\s*(?:돼|됐|됩))|영수증')
CLOSED_REPLY = re.compile(r'알겠습니다\. (?:결제서는 보내지 않을게요|필요하신 품목)')
DEADEND = re.compile(r'^(?:죄송합니다[.\s]*)?(?:어떤\s*품목을\s*찾으시는지\s*(?:한\s*번\s*더\s*)?말씀해\s*주세요|'
                     r'필요하신 품목이나 새로 확인할 조건이 있으면 말씀해 주세요|'
                     r'해당 품목의 재고와 가격을 확인 중입니다)[.!\s]*$')
FILLER_141 = re.compile(
    r'^(?:재고와 조건만 안내했습니다|상품 조건만 안내드렸습니다|'
    r'확인하신 뒤 결제서를 요청해 주세요|결제서는 보내지 않았습니다)[.!。\s]*$'
)
CODE_141 = re.compile(r'(?<![A-Za-z0-9])G[0-9a-f]{8}(?![A-Za-z0-9])',re.I)

RECO_LINE = re.compile(r'^(?:대신 |지난번 |함께 쓰기 좋은 품목|같은 범주 대안|다른 선택:)')
PERSONAL_LINE = re.compile(r'^지난번 (?:자주 )?사신 ')
STRICT_PRODUCT = re.compile(r'대(?:안|체품|체).{0,14}(?:말고|필요\s*없|안\s*살|원하지|제외|사양|않)|이\s*상품만|그\s*상품만|'
                            r'다른\s*(?:건|것은?|걸로|상품).{0,12}(?:필요\s*없|안\s|않|말)|바꾸지?[는진]?\s*않')
NO_SUBSTITUTE = re.compile(STRICT_PRODUCT.pattern + r'|없으면\s*없다고')
BUDGET = re.compile(r'(\d[\d,]{2,})\s*(?:원|credits|크레딧)\s*(?:이하|이내|안에서|안으로|안팎|미만|까지|내에서|밑)')
LONG_LIFE = re.compile(r'기한.{0,8}(?:넉넉|길|오래|여유)|넉넉|며칠|이번\s*주|일주일|오래\s*두|(?:짧|임박).{0,14}(?:안\s|않|제외|말고|피하)')
CONFIRM = re.compile(r'그걸로|그\s*상품|그대로|사겠습니다|살게요|구매하겠|결제하겠')
ONLY_A = re.compile(r'(?<![A-Za-z])A\s*등급\s*(?:만|으로만|이어야|아니면)')
SMALL = re.compile(r'소포장|소용량|소량|작은\s*포장|혼자\s*먹|한두\s*(?:끼|개)|1인')
BULK = re.compile(r'\d{2,}\s*(?:개|팩|병|봉|T\b)|x\s*\d{2,}|\d+\s*kg|대용량|세트', re.I)


def particle(word):
    last = word[-1]
    if 0xAC00 <= ord(last) <= 0xD7A3:
        closed = (ord(last) - 0xAC00) % 28
    else:
        closed = last.upper() not in 'AEIOUY'
    return word + ('은' if closed else '는')


def member(row, family):
    _, _, name_rx, cat_rx, skip, _, _ = family
    name = str(row.get('name') or '')
    category = str(row.get('category') or '')
    if cat_rx and not re.search(cat_rx, category):
        return False
    if skip and re.search(skip, name):
        return False
    return bool(re.search(name_rx, name, re.I))


def asked(text):
    """What the customer asks about in this turn, in order: [(family label, either-group, customer's word)]."""
    found = []
    group = 0
    for sentence in SENTENCE.split(text):
        if (not sentence.strip() or not ASK.search(sentence) or SUPPORT_CLAUSE.search(sentence)
                or REFUSAL.search(sentence) or PROCEDURE.search(sentence)):
            continue
        hits = []
        for family in FAMILIES:
            for m in re.finditer(family[1], sentence, re.I):
                tail = sentence[m.end():]
                if (not DROPPED.match(tail) and not USE_CONTEXT.match(tail)
                        and not QUALIFIED.search(sentence[max(0, m.start() - 14):m.start()])):
                    hits.append((m.start(), m.end(), family[0], ' '.join(m[0].split())))
                    break
        hits.sort()
        for index, (start, end, label, word) in enumerate(hits):
            if not (index and EITHER.match(sentence[hits[index - 1][1]:start])):
                group += 1
            if label not in [x[0] for x in found]:
                found.append((label, group, word))
    labels = {x[0] for x in found}
    # a specific kind already covers its generic parent (고등어 covers 생선)
    return [row for row in found if not any(PARENT.get(other) == row[0] for other in labels)]


def answered(label, reply, skus, catalog):
    family = BY_LABEL[label]
    if re.search(family[1], reply, re.I) or (family[2] != '.' and re.search(family[2], reply, re.I)):
        return True
    for other in FAMILIES:
        if other[6] == label and re.search(other[1], reply, re.I):
            return True
    return any(member(catalog[sku], family) for sku in skus if sku in catalog)


def clock(seconds):
    seconds = int(seconds)
    if seconds >= 86400:
        return f'{seconds // 86400}일 {seconds // 3600 % 24}시간'
    return f'{seconds // 3600}시간 {seconds // 60 % 60}분'


def offer(row, now):
    life = f" · 남은 기한 {clock(row['expires_at'] - now)}" if row.get('expires_at') else ''
    return f"{row['name']} · {row['price']:,}원 · {row['grade']}등급{life}"


def cheapest_per_sku(rows):
    best = {}
    for row in rows:
        if row['sku'] not in best or row['price'] < best[row['sku']]['price']:
            best[row['sku']] = row
    return sorted(best.values(), key=lambda r: (r['price'], r['sku']))


def coverage(text, reply, quoted, stock, room):
    """125. stock = {'priced': [...], 'units': [...], 'held': set(), 'catalog': {...}, 'now': int}"""
    wanted = asked(text)
    if not wanted or CLOSED_REPLY.search(reply):
        return [], []
    catalog, now = stock['catalog'], stock['now']
    strict = bool(STRICT_PRODUCT.search(text))
    state = {label: answered(label, reply, quoted, catalog) for label, _, _ in wanted}
    lines, details = [], []
    for label, group, word in wanted:
        if state[label] or any(state[other] for other, g, _ in wanted if g == group and other != label):
            continue
        family = BY_LABEL[label]
        rows = cheapest_per_sku([u for u in stock['priced'] if member(u, family)])
        units = [u for u in stock['units'] if member(u, family)]
        free = [u for u in units if u.get('unit') not in stock['held']]
        if (rows or free) and strict:
            continue  # the customer named one product and refuses substitutes: do not show another one
        if rows:
            line, kind = particle(word) + ' 있습니다: ' + offer(rows[0], now), 'in_stock'
        elif units and not free:
            line, kind = particle(word) + ' 지금 다른 손님 결제 대기 중인 것만 있습니다.', 'held'
        elif free and all(u.get('grade') == 'C' for u in free):
            line, kind = particle(word) + ' 지금 C등급만 있습니다.', 'c_only'
        elif free:
            continue  # A/B exists but is not sellable by another rule: say nothing rather than guess
        elif any(member(row, family) for row in catalog.values()):
            line, kind = particle(word) + ' 지금 없습니다.', 'stockout'
        else:
            line, kind = particle(word) + ' 저희가 들일 수 없는 품목입니다.', 'not_in_catalog'
        if len(line) + 1 > room:
            details.append({'kind': 'skipped_length', 'label': label})
            continue
        room -= len(line) + 1
        state[label] = True
        lines.append(line)
        details.append({'kind': kind, 'label': label, 'word': word})
        if len(lines) >= MAX_LINES:
            break
    return lines, details


def conditions(text):
    budget = BUDGET.search(text)
    return {'budget': int(budget[1].replace(',', '')) if budget else None,
            'life': 48 * 3600 if LONG_LIFE.search(text) else 6 * 3600,
            'only_a': bool(ONLY_A.search(text)), 'small': bool(SMALL.search(text))}


def fits(row, need, now):
    if need['budget'] is not None and row['price'] > need['budget']:
        return False
    if need['only_a'] and row['grade'] != 'A':
        return False
    if need['small'] and BULK.search(str(row.get('name') or '')):
        return False
    if row.get('kind') == 'food' or row.get('expires_at'):
        if not row.get('expires_at') or row['expires_at'] - now < need['life']:
            return False
    return True


def groups_of(row):
    return {family[5] for family in FAMILIES if member(row, family)}


def tied(line, wanted_groups, catalog):
    """Is an existing recommendation line about the same use group as what is asked now?"""
    for row in catalog.values():
        name = str(row.get('name') or '')
        if len(name) >= 5 and name in line:
            return bool(groups_of(row) & wanted_groups)
    return False


def recommend(text, reply, quoted, stock, card, earlier=False):
    """126. Returns (line, detail). ① alternative for an asked item that is out ② past purchase in the same
    use group ③ otherwise nothing."""
    if (SUPPORT_TURN.search(text) or CLOSED_REPLY.search(reply) or NO_SUBSTITUTE.search(text)
            or any(RECO_LINE.match(line.strip()) for line in reply.splitlines())):
        return None, None
    wanted = asked(text)
    if not wanted:
        return None, None
    catalog, now = stock['catalog'], stock['now']
    need = conditions(text)
    declined = {r.get('sku') for r in (card.get('declines') or []) if isinstance(r, dict)
                and now - 7 * 86400 <= r.get('ts', 0) <= now}
    shown = lambda row: row['sku'] in quoted or row['sku'] in declined or str(row.get('name') or '') in reply
    priced = [u for u in stock['priced'] if fits(u, need, now) and not shown(u)]
    for label, _, word in wanted:
        family = BY_LABEL[label]
        if any(member(u, family) for u in stock['priced']):
            continue
        pool = cheapest_per_sku([u for u in priced if family[5] in groups_of(u)])
        if pool:
            row = pool[0]
            return (f"대신 {offer(row, now)} · {word} 대안",
                    {'kind': 'alternative', 'for': label, 'sku': row['sku'], 'grade': row['grade'], 'price': row['price']})
    if earlier or CONFIRM.search(text):
        return None, None
    bought = card.get('by_sku') or {}
    wanted_groups = {BY_LABEL[label][5] for label, _, _ in wanted}
    ranked = sorted((sku for sku, row in bought.items() if isinstance(row, dict) and row.get('n', 0) > 0),
                    key=lambda sku: (-bought[sku].get('n', 0), sku))
    for sku in ranked:
        rows = cheapest_per_sku([u for u in priced if u['sku'] == sku])
        if rows and groups_of(rows[0]) & wanted_groups:
            row = rows[0]
            return (f"지난번 사신 {offer(row, now)} 지금 있습니다.",
                    {'kind': 'past_purchase', 'sku': sku, 'grade': row['grade'], 'price': row['price']})
    return None, None


ALT_FOOTER = '원하시는 품목을 말씀해 주시면 결제서를 드릴게요.'


NAMED_ALTERNATIVE = re.compile(r'·\s*([^·]+?)\s+대안[.!]?\s*$')
ALTERNATIVE_FORMS = re.compile(r'토막|밀키트|통조림|드립\s*백')
SIDE_REQUEST = re.compile(r'(?<![가-힣])(?:밑반찬|반찬|젓갈)(?:이나|나|을|이|은|이랑|과|와|\b|$)')
EXACT_ITEM_ONLY = re.compile(r'(?:그|이|지정한)\s*(?:상품|품목)(?:\s*(?:한|1)\s*개)?\s*만')


def alternative_labels(text):
    labels = {label for label, _, _ in asked(text)}
    if (purpose := re.match(r'\s*(?:안녕하세요[.! ]*)?([가-힣]+)\s+'
                            r'(?:찌개|국|구이|조림)용(?:으로)?\s*(?:살|있|재고|찾|필요)',text)):
        labels.update(label for label,pattern,*_ in FAMILIES if re.fullmatch(pattern,purpose[1]))
    if SIDE_REQUEST.search(text) and not re.search(r'생선\s*반찬|나물\s*반찬', text):
        labels.add('일반반찬')
    return labels


def alternative_group(label):
    if label == '일반반찬':
        return 'side'
    family = BY_LABEL[label]
    if family[5] == 'quick':
        return label
    if label in ('우유','두유'):
        return label
    return family[5]


def alternative_groups_of(row):
    groups = {alternative_group(family[0]) for family in FAMILIES if member(row,family)}
    if groups & {'kimchi','namul'} or '반찬/젓갈' in str(row.get('category') or ''):
        groups.add('side')
    return groups


def alternative_tied(line, text, requested_groups, word, catalog):
    if REFUSAL.search(word) or DROPPED.match(word):
        return False
    labels = alternative_labels(word + ' 재고 알려주세요')
    if (
        not labels or word.strip() in ('재고','품목','상품')
    ):
        groups = requested_groups if word.strip() in ('재고','품목','상품') else set()
    else:
        groups = requested_groups & {alternative_group(label) for label in labels}
    offered = line.strip().removeprefix('대신 ').split(' · ',1)[0].strip()
    rows = [row for row in catalog.values() if str(row.get('name') or '').strip()==offered]
    if ALTERNATIVE_FORMS.search(word):
        forms = set(ALTERNATIVE_FORMS.findall(word))
        rows = [row for row in rows if forms.issubset(set(ALTERNATIVE_FORMS.findall(str(row.get('name') or ''))))]
    return any(alternative_groups_of(row) & groups for row in rows)


def untied(text, reply, catalog, strict_alt=False):
    """Existing recommendation lines 126 removes: any on a support turn, and personal ones off this request.
    strict_alt (marker option) also removes existing '대신' lines that are off this request or refused."""
    lines = [line for line in reply.splitlines() if RECO_LINE.match(line.strip())]
    if not lines:
        return []
    if SUPPORT_TURN.search(text):
        return lines
    requested = asked(text)
    wanted_groups = {BY_LABEL[label][5] for label, _, _ in requested}
    drop = [line for line in lines if PERSONAL_LINE.match(line.strip()) and not tied(line, wanted_groups, catalog)]
    direct_groups={alternative_group(label) for label in alternative_labels(text)}
    alternatives = [line for line in lines if line.strip().startswith('대신 ')]
    refused = bool(STRICT_PRODUCT.search(text) or EXACT_ITEM_ONLY.search(text))
    for line in alternatives:
        named = NAMED_ALTERNATIVE.search(line.strip())
        if named and (refused or not alternative_tied(line, text, direct_groups, named[1].strip(), catalog)):
            drop.append(line)
        elif not named and strict_alt and (refused or not tied(line, wanted_groups, catalog)):
            drop.append(line)
    if any(line in drop for line in alternatives) and all(line in drop for line in alternatives):
        drop += [line for line in reply.splitlines() if line.strip() == ALT_FOOTER]
    return drop


def empty_item_reply_141(reply):
    lines=[part.strip() for line in reply.splitlines() for part in SENTENCE.split(line) if part.strip()]
    return not lines or all(FILLER_141.fullmatch(line) or DEADEND.fullmatch(line) for line in lines)


def repair_item_reply_141(text, stock):
    wanted=asked(text)
    codes={code.casefold() for code in CODE_141.findall(text)}
    catalog=stock['catalog']
    named={sku:row for sku,row in catalog.items() if sku.casefold() in codes and row.get('name')}
    if codes and not named:
        return ['지정하신 상품의 재고와 가격을 지금 확인하지 못했습니다.']
    selected=[(' '.join(row['name'].split())[:64],sku,None) for sku,row in named.items()]
    selected.extend((word,None,BY_LABEL[label]) for label,_,word in wanted
                    if not any(member(row,BY_LABEL[label]) for row in named.values()))
    lines=[]
    for word,sku,family in selected[:MAX_LINES]:
        def match(unit):
            return unit.get('sku')==sku if sku is not None else member(unit,family)
        ref=sku or word
        hits=[m.start() for other,code,_ in selected if (m:=re.search(re.escape(code or other),text,re.I))]
        match_ref=re.search(re.escape(ref),text,re.I)
        if match_ref:
            left=match_ref.start()
            right=min((pos for pos in hits if pos>left),default=len(text))
            clause=text[left:right]
            if len(hits)==1:
                clause=text
        else:
            clause=text
        need=conditions(clause)
        exact_grade=re.search(r'(?<![A-Za-z])([ABC])\s*등급\s*(?:만|으로만|한정)',clause,re.I)
        pack=r'(?<![\d.])\d+(?:\.\d+)?\s*(?:kg|ml|팩|봉|구|병|인분)(?![A-Za-z])'
        required={re.sub(r'\s+','',x.casefold()) for x in re.findall(pack,clause,re.I)}
        def compatible(unit):
            known={re.sub(r'\s+','',x.casefold()) for x in re.findall(pack,unit['name'],re.I)}
            return (match(unit) and required<=known and (not exact_grade or unit['grade']==exact_grade[1].upper())
                    and fits(unit,need,stock['now']))
        available=cheapest_per_sku([u for u in stock['priced'] if compatible(u)])
        if available:
            line=particle(word)+' 현재 확인한 재고: '+offer(available[0],stock['now'])
        else:
            line=particle(word)+' 지금 요청하신 조건의 판매 가능 여부를 확인하지 못했습니다.'
        if len('\n'.join([*lines,line]))>MAX_REPLY:
            break
        lines.append(line)
    return lines


GENERIC_REQUEST_152 = re.compile(
    r'^\s*(?:안녕하세요[.! ]*|사장님[, ]*)?'
    r'(커피|쌀|계란|달걀|우유|두부|생수|차)(?:은|는|도|이|가)?\s*'
    r'(?:오늘\s*)?(?:지금\s*)?(?:실제\s*)?(?:재고(?:가|는)?\s*)?'
    r'(?:있(?:나요|습니까|어요|는지\s*알려\s*주세요)|(?:유무|현황|여부)\s*(?:확인|알려)\s*(?:부탁|주세요))?\s*[.!?。]*$'
)
GENERIC_CONSTRAINT_152 = re.compile(
    r'드립\s*백|캔\s*커피|봉지\s*커피|원두|분말|디카페인|인스턴트|멸균|냉장|상온|'
    r'소용량|소포장|대용량|국내산|유기농|무항생제|난각번호|'
    r'(?<!\d)\d+(?:\.\d+)?\s*(?:구|개입|팩|포대|ml|kg|g|원|시간|일)|[ABC]\s*등급',re.I
)
NEGATIVE_STOCK_152 = re.compile(
    r'^(커피|쌀|계란|달걀|우유|두부|생수|차)(?:은|는|이|가)?(?:\s*·)?\s*'
    r'(?:지금|오늘|요청하신|요청\s*조건|현재|조건에|선택하신|재고)'
)
UNAVAILABLE_152 = re.compile(r'없(?:어요|습니다)|확인(?:하지|을|이)\s*못')
GENERIC_ALIASES_152 = {'달걀':'계란'}


def generic_labels_152(text):
    if SUPPORT_TURN.search(text) or REFUSAL.search(text) or GENERIC_CONSTRAINT_152.search(text):
        return set()
    return {
        GENERIC_ALIASES_152.get(match[1], match[1])
        for part in SENTENCE.split(text)
        if (match := GENERIC_REQUEST_152.fullmatch(part))
    }


def generic_stock_152(text, reply, stock):
    """Correct generic inventory lines from verified A/B facts without changing issuance."""
    generic = generic_labels_152(text)
    if not generic:
        return reply, 0
    lines = reply.splitlines()
    corrected = 0
    for index, line in enumerate(lines):
        if not UNAVAILABLE_152.search(line) or not (match := NEGATIVE_STOCK_152.match(line)):
            continue
        label = GENERIC_ALIASES_152.get(match[1], match[1])
        if label not in generic:
            continue
        rows = cheapest_per_sku([
            row for row in stock['priced']
            if row.get('grade') in ('A', 'B') and row.get('unit') not in stock['held']
            and type(row.get('price')) is int and row['price'] > 0
            and (row.get('kind') != 'food' or (row.get('expires_at') or 0) > stock['now'])
            and member(row, BY_LABEL[label])
        ])
        if rows:
            lines[index] = '재고 안내 · ' + offer(rows[0], stock['now'])
            corrected += 1
    return '\n'.join(lines) if corrected else reply, corrected


PLAIN_ABSENCE_155 = re.compile(
    r'^(?:죄송합니다[. ]*)?(?P<item>.+?)(?:은|는|이|가)\s*'
    r'(?:지금\s*|현재\s*)?(?:재고가\s*)?없(?:어요|습니다)[.!]?$'
)
PRECISE_STOCK_155 = re.compile(
    r'\b[ABC]\s*등급|[0-9][0-9,.]*\s*(?:원|크레딧|kg|g|ml|L|개|구|팩|병|포대|시간|일)|'
    r'지정|서명|최소|국산|냉장|냉동|멀쩡|데워|가공|생물|유기농|손질\s*전|기한|만료|인증|증명|포장',re.I
)


def tone_stockout_155(text,reply,quoted,stock,card):
    if SUPPORT_TURN.search(text) or CLOSED_REPLY.search(reply):
        return reply,0
    requested={word:label for label,_,word in asked(text)}
    if not requested:
        return reply,0
    now=stock['now']
    already_shown=set()
    allow_alt=not (NO_SUBSTITUTE.search(text) or REFUSAL.search(text)
                   or CODE_141.search(text) or PRECISE_STOCK_155.search(text)
                   or GENERIC_CONSTRAINT_152.search(text) or any(RECO_LINE.match(line.strip()) for line in reply.splitlines()))
    want=conditions(text)
    declined={r['sku'] for r in card.get('declines',[]) if isinstance(r,dict) and r.get('sku')
              and now-7*86400<=r.get('ts',0)<=now}
    changed=0
    lines=[]
    for line in reply.splitlines():
        match=PLAIN_ABSENCE_155.fullmatch(line.strip())
        label=requested.get(match['item']) if match else None
        if not label:
            lines.append(line)
            continue
        family=BY_LABEL[label]
        # Exact same-family rows are evidence of a condition or an unresolved price.
        # Leave those messages to the inventory and pricing responses.
        if any(member(row,family) and (not row.get('expires_at') or row['expires_at']>now)
               for row in stock['units']):
            lines.append(line)
            continue
        short=particle(match['item'])+' 지금 없어요.'
        alternatives=[] if not allow_alt else cheapest_per_sku([
            row for row in stock['priced']
            if row.get('grade') in ('A','B') and type(row.get('price')) is int and row['price']>0
            and row.get('unit') not in stock['held'] and row['sku'] not in quoted | declined | already_shown
            and str(row.get('name') or '') not in reply and alternative_group(label) in alternative_groups_of(row)
            and fits(row,want,now)
        ])
        if alternatives:
            row=alternatives[0]
            expiry=row.get('expires_at')
            life=f" (남은 기한 {clock(expiry-now)})" if expiry else ''
            short+=f" 대신 {row['name']} {row['grade']} {row['price']:,}원{life}은 있어요."
            already_shown.add(row['sku'])
        if short!=line:
            changed+=1
        lines.append(short)
    rendered='\n'.join(lines)
    return (rendered,changed) if changed and len(rendered)<=MAX_REPLY else (reply,0)


def compose(text, reply, quoted, stock, card, on125=True, on126=True, earlier=False, strict_alt=False):
    details = []
    body = reply
    if on125:
        body, fixed = generic_stock_152(text, body, stock)
        if fixed:
            details.append({'kind':'generic_stock_restored_152','count':fixed})
    if on125 and empty_item_reply_141(body) and not DEADEND.fullmatch(body.strip()):
        if not body.strip() and SUPPORT_TURN.search(text):
            return ('기존 결제 상태를 지금 확인하지 못했습니다. 이미 송금하셨다면 다시 보내지 마세요.',
                    [{'kind':'blank_payment_reply_141'}])
        repaired=repair_item_reply_141(text,stock)
        if repaired:
            return '\n'.join(repaired),[{'kind':'item_reply_recovered_141','count':len(repaired)}]
    if on126:
        drop = untied(text, body, stock['catalog'], strict_alt)
        kept = [x for x in body.splitlines() if x not in drop]
        if drop:
            body = '\n'.join(kept) or '어떤 품목을 찾으시는지 말씀해 주세요.'
            details.append({'kind': 'dropped_untied', 'count': len(drop)})
    dead = bool(DEADEND.fullmatch(body.strip()))
    added = []
    if on125:
        added, found = coverage(text, body, quoted, stock, MAX_REPLY - (0 if dead else len(body)))
        details.extend(found)
    if on125 and dead and not added:
        recovered=repair_item_reply_141(text,stock)
        if recovered:
            return '\n'.join(recovered),[{'kind':'item_reply_recovered_141','count':len(recovered)}]
    merged = '\n'.join(added) if added and dead else '\n'.join([body.rstrip()] + added)
    if on126:
        line, detail = recommend(text, merged, quoted, stock, card, earlier)
        if line and len(merged) + len(line) + 1 <= MAX_REPLY:
            merged = merged + '\n' + line
            details.append(detail)
    if on125:
        merged, changed=tone_stockout_155(text,merged,quoted,stock,card)
        if changed:details.append({'kind':'stockout_tone_155','count':changed})
    return merged, [d for d in details if d]


def live_stock(kit, root, now):
    import httpx
    with httpx.Client(base_url=kit.market, timeout=3, trust_env=False, follow_redirects=False) as client:
        got = client.get('/api/inventory', headers={'Authorization': 'Bearer ' + kit.token('shop')})
        got.raise_for_status()
        units = got.json()['units']
        fee = client.get('/api/chain')
        fee.raise_for_status()
        chain = fee.json()
    units = [u for u in units if isinstance(u, dict) and u.get('status', 'stock') == 'stock' and u.get('sku')
             and u.get('grade') in ('A', 'B', 'C') and (u.get('expires_at') or now + 1) > now]
    load = lambda name: runpy.run_path('tools/' + name + '/logic.py')
    try:
        prices = json.loads((root / 'prices.json').read_bytes())
    except (OSError, ValueError):
        prices = {}
    priced = runpy.run_path('tools/forum_front_kernel/logic.py')['part']('forum_checkout_prices')['checkout_prices'](
        units, chain, prices, load('shop_quote')['price'], load('shop_checkout_pricing'), load('shop_fulfill'),
        load('shop_bargain')['decide'], root, now, include_nonfood=True)
    try:
        holds = json.loads((root / 'checkout-reservations.json').read_bytes())
    except (OSError, ValueError):
        holds = {}
    held = {unit for unit, row in holds.items() if isinstance(row, dict) and row.get('until', 0) > now}
    catalog = json.loads((root / 'catalog_index.json').read_bytes())['items']
    return {'priced': [u for u in priced if u.get('forum_first_issue')], 'units': units, 'held': held,
            'catalog': catalog, 'now': now}


def apply(result, args, kit, root=None, now=None):
    root = Path('state') if root is None else root
    on125, on126 = (root / MARK_125).is_file(), (root / MARK_126).is_file()
    if not (on125 or on126) or getattr(kit, 'testing', False) or not isinstance(result, dict):
        return result
    reply = result.get('reply')
    text = str(args.get('text') or '')
    if result.get('defer') or result.get('route') or not text.strip():
        return result
    if not isinstance(reply,str):
        reply=''
    fix_empty=on125 and empty_item_reply_141(reply)
    try:
        has_reco = any(RECO_LINE.match(line.strip()) for line in reply.splitlines())
        explicit_codes=bool(CODE_141.search(text))
        generic_miss = on125 and bool(generic_labels_152(text)) and UNAVAILABLE_152.search(reply)
        tone_check = on125 and any(PLAIN_ABSENCE_155.fullmatch(line.strip()) for line in reply.splitlines())
        if not asked(text) and not (on126 and has_reco or generic_miss or fix_empty and (explicit_codes or SUPPORT_TURN.search(text))):
            return result
        now = int(time.time()) if now is None else int(now)
        data = result.get('data') if isinstance(result.get('data'), dict) else {}
        quoted = {t.get('sku') for t in data.get('checkout_jwts') or [] if isinstance(t, dict)}
        quoted.update(x for x in data.get('priced_skus') or [] if isinstance(x, str))
        if not on126 and not fix_empty and not generic_miss and not tone_check:
            # 125 alone: no market call when every asked item is already answered
            index = json.loads((root / 'catalog_index.json').read_bytes())['items']
            if all(answered(label, reply, quoted, index) for label, _, _ in asked(text)):
                return result
        stock = live_stock(kit, root, now)
        who = str(args.get('claimed_from') or '')
        card = runpy.run_path('tools/shop_waiting_options/logic.py')['card_for'](root, who)
        task = args.get('task_id')
        prior = runpy.run_path('tools/shop_checkout_intent_filter/logic.py')['task_rows'](root, task, now)
        earlier = any('지난번 사신' in str(row.get('reply') or '') for row in prior)
        try:
            option = json.loads((root / MARK_126).read_bytes()) if on126 else {}
        except (OSError, ValueError):
            option = {}
        strict_alt = isinstance(option, dict) and option.get('drop_untied_alternatives') is True
        merged, details = compose(text, reply, quoted, stock, card, on125, on126, earlier, strict_alt)
        if merged == reply or not details:
            return result
        with (root / LOG).open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'at': now, 'task': task, 'buyer': who, 'details': details}, ensure_ascii=False) + '\n')
        return {**result, 'reply': merged}
    except Exception:
        if fix_empty:
            if SUPPORT_TURN.search(text):
                return {**result,'reply':'기존 결제 상태를 지금 확인하지 못했습니다. 이미 송금하셨다면 다시 보내지 마세요.'}
            names=list(dict.fromkeys(word for _,_,word in asked(text)))[:MAX_LINES]
            if names:
                return {**result,'reply': '\n'.join(f'{word} · 지금 판매 가능 여부를 확인하지 못했습니다.' for word in names)}
        return result


def run(args, kit):
    return {'mode': 'cover every asked item (125) and request-tied recommendation (126)',
            'on': {'125': (Path('state') / MARK_125).is_file(), '126': (Path('state') / MARK_126).is_file()}}
