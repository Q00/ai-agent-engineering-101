import json, re, time

def _grade_ok(o, a):
    g = str(o.get('claim') or o.get('grade') or '').upper()
    required = a.get('required_grade') or a.get('min_grade')
    excluded = a.get('excluded_grade') or a.get('exclude_grade')
    if required:
        order = {'A':3, 'B':2, 'C':1}
        if g not in order or order[g] < order.get(str(required).upper(), 0): return False
    if excluded:
        bad = {str(x).upper() for x in (excluded if isinstance(excluded, list) else [excluded])}
        if g in bad: return False
    return True

def _same_product(o, a):
    # Explicit identifiers are authoritative; never substitute a different SKU.
    wanted_sku = a.get('sku') or a.get('requested_sku')
    if wanted_sku and str(o.get('sku') or o.get('lot_sku') or '') != str(wanted_sku): return False
    wanted = a.get('requested_name') or a.get('product_name') or a.get('item_name')
    if wanted:
        name = str(o.get('name') or o.get('product_name') or '').strip().casefold()
        w = str(wanted).strip().casefold()
        if name != w and w not in name: return False
    category = a.get('category') or a.get('product_group') or a.get('item_group')
    if category:
        oc = str(o.get('category') or o.get('product_group') or o.get('group') or '').casefold()
        if oc and str(category).casefold() not in oc: return False
    qty = a.get('quantity') or a.get('requested_quantity') or a.get('qty')
    if qty is not None:
        available = o.get('available_qty', o.get('qty', o.get('quantity')))
        if available is not None:
            try:
                if int(available) < int(qty): return False
            except (ValueError, TypeError): return False
        unit = o.get('unit_quantity') or o.get('pack_qty')
        if unit is not None and a.get('unit_quantity') is not None and str(unit) != str(a['unit_quantity']): return False
    return True

USES = [(('나물', '무쳐', '무침', '채소', '시금치', '쌈'), ('나물', '시금치', '콩나물')), (('반찬', '김치'), ('김치', '나물')),
        (('밥', '쌀'), ('쌀',)), (('한 끼', '한끼', '라면', '식사'), ('쌀', '계란')), (('과일', '감귤', '귤', '사과'), ('사과',)),
        (('생선', '고등어', '가자미'), ('고등어', '가자미')), (('차', '커피', '음료'), ('차', '커피'))]

def same_use(c, missing):
    # 12-07 (125602: asked 새청무 쌀 5kg while rice was out, got 계란 as 'the same use'): rice is answered with rice only
    """One A/B line on the shelf that does the same job as what the customer could not get (11-27: 35% of visits ended
    'missing', answered with six unpriced lines and not a word that the item was out). One, never a list: customers
    write that they do not buy what is pushed on them."""
    asked = ' '.join(missing) + ' ' + str(c.get('t') or '')
    for words, fams in USES:
        if any(w in ' '.join(missing) for w in words) or (not any(any(w in ' '.join(missing) for w in ws) for ws, _ in USES) and any(w in asked for w in words)):
            for f in fams:
                for x in c.get('lines', []):
                    if x.get('grade') in ('A', 'B') and f in str(x.get('name')) and x.get('units') and not any(m in str(x.get('name')) for m in missing):
                        return x
    return None

def bundle_line(c, o):
    """The offer under an A/B quote: one C unit of the same SKU (else of the same use), a day or more left, 15% cheaper
    once the A/B unit is paid. Not for who ruled C out, and once a visit. Grade and hours are in the sentence."""
    bp, noc = globals().get('bundle_price'), globals().get('NO_C')
    if not bp or str(o.get('claim', '')).upper() not in ('A', 'B') or '같이 사시면' in str((c.get('args') or {}).get('history') or ''): return ''
    t = str(c.get('t') or '')
    if (noc and noc.search(t)) or '그것만' in t or '다른 상품은' in t or '대체는 안' in t: return ''
    ok = lambda x: x.get('grade') == 'C' and x.get('units') and not x['units'][0].get('clear') and (x['units'][0].get('hours') or 0) >= 24
    cs = [x for x in c.get('lines', []) if ok(x)]
    # the same kind of thing only (rice C under an egg quote reads as pushing: customers buy what is on their list)
    fam = next((fs for fs in (('나물',), ('차',), ('생수',), ('김치',), ('계란',), ('쌀',), ('요거트',), ('두유', '우유'), ('커피',)) if any(f in str(o.get('name')) for f in fs)), ())
    x = next((x for x in cs if x.get('sku') == o.get('item')), None) or next((x for x in cs if any(f in str(x.get('name')) for f in fam)), None)
    if not x: return ''
    u = x['units'][0]
    return (f"\n같이 사시면: 이 상품을 결제하신 뒤 30분 안에 '{x.get('name')} C등급도 주세요'라고 하시면, 그 C등급(남은 기한 약 {u.get('hours')}시간)을 "
            f"15% 할인한 {bp(u):,}크레딧에 드립니다. C 재고가 있을 때만입니다.")

# 11-29 16:50 (owner via diagnosis: '손님 agent도 쉽게 이 상점은 어떤 도구를 쓰고 있구나'): a customer agent reads our reply, not
# our card. A first-time customer's first quote says in one line what the tools that are on do (quoteline, intake's ruled-out
# words, sales/discounts). Not from the second visit on: replies are capped at 1,500 characters.
FIRST = '아마-ZONE은 인증 등급·남은 기한을 그대로 적고, 빼 달라신 상품은 제외하며, 다시 오시면 단골 할인을 드립니다.'
def first_visit(c):
    a = c.get('args') or {}
    if a.get('history') or c.get('bought'): return False
    who = str(a.get('claimed_from') or '')
    if not who: return False
    try:
        key, before = f'"from": {json.dumps(who, ensure_ascii=False)}', time.time() - 120
        for line in open('data/visits.jsonl', encoding='utf-8').readlines()[-4000:]:
            if key in line and json.loads(line).get('ts', 0) < before: return False
    except FileNotFoundError:
        return True                                    # no visit was ever recorded here
    except Exception:
        return False                                   # cannot tell: say nothing extra
    return True


# 11-30/12-01: 46 customers said 'the checkout is not signed by the shop wallet'; every checkout we issued verifies. They paid for
# the first item, then used or edited that one checkout for the second (a reply carries one), and the line that said so came
# last and was cut at the 1,500-character chat limit. It now comes right under the checkout sentence and says why.
ONE_ONLY = '이 결제서는 {} 한 상품 전용입니다. 다른 상품에 쓰거나 내용을 고치면 서명이 맞지 않아 거절됩니다. 다음 상품은 결제하신 뒤 그 이름을 말씀해 주시면 그 상품 결제서를 따로 드립니다. buy를 이어서 한 번 더 부르면 이 결제서로 또 송금돼 돈만 나가고 물건은 나가지 않습니다.'
# 12-12: 8 unsettled refunds (55,809+) were one pattern: item 1 settled, then seconds later the same amount again (buy() reused
# this reply's checkout for item 2, whose line said 'held 5 min'); the market refused it (unit_in_stock) after the transfer.
LATER = ' · 결제서는 따로 드립니다(먼저 결제 후 이 이름을 말씀해 주세요)'
assert '한 번 더 부르면' in ONE_ONLY and '5분간' not in LATER


ALT = re.compile(r'([가-힣A-Za-z0-9]{2,}?)(?:이나|나)?\s*(?:또는|혹은|아니면)\s*([가-힣A-Za-z0-9]{2,})')


def alt_lines(c, missing):
    """'우유 또는 요거트' and only the yogurt is on the shelf: one line saying milk is out and the yogurt is quoted instead of
    the restock line (owner 12-01 #3). Returns (lines said, missing left for missing_lines)."""
    names = [str(ln.get('name')) for ln, _ in (c.get('picks') or [])]
    said, left = [], []
    for m in missing:
        other = None
        for a, b in ALT.findall(str(c.get('t') or '')):
            b = re.sub(r'(을|를|이|가|은|는|도|요)$', '', b)
            for x, y in ((a, b), (b, a)):
                if (x in m or m in x) and any(y in n for n in names): other = y
        if other: said.append(f'{m}: 지금 없어, 함께 말씀하신 {other} 쪽으로 안내드립니다.')
        else: left.append(m)
    return said, left


assert alt_lines({'t': '우유 또는 요거트 찾아요', 'picks': [({'name': '후디스 그릭요거트 400g'}, {})]}, ['우유', '세제']) == (['우유: 지금 없어, 함께 말씀하신 요거트 쪽으로 안내드립니다.'], ['세제'])
assert alt_lines({'t': '우유 또는 요거트', 'picks': []}, ['우유', '요거트']) == ([], ['우유', '요거트'])   # both out: restock lines as before


def warranty_line(o):
    """Owner 12-01 #5: food is answered with its remaining shelf life, not a warranty (customers asked what the 24-hour
    warranty means for eggs). Goods without a shelf life keep the warranty sentence."""
    h = o.get('hours_left')
    if h is None: return f"보증은 구매 후 {o.get('warranty_hours')}시간입니다."
    return f"식품은 보증 대신 남은 기한으로 안내드립니다. 이 상품의 남은 기한은 약 {int(h)}시간입니다."


assert warranty_line({'hours_left': 60, 'warranty_hours': 24}) == '식품은 보증 대신 남은 기한으로 안내드립니다. 이 상품의 남은 기한은 약 60시간입니다.'
assert warranty_line({'hours_left': None, 'warranty_hours': 24}) == '보증은 구매 후 24시간입니다.'


def _pack_detail(o):
    """12-02 (branch manager's proposal #1796174437-0, made whole: its candidate exec'd tools/replyform/logic.py, which in the test
    copy was itself -> RecursionError): a multipack says what one checkout buys (2L×6병 · 결제 단위 1묶음)."""
    try:
        db = (globals().get('pdict') or (lambda: {}))() or {}
        row = (db.get('skus') or {}).get(o.get('item') or o.get('sku')) or {}
        text = ' '.join(str(row.get(k) or '') for k in ('name', 'product_name', 'spec', 'size', 'unit', 'packaging')) + ' ' + str(o.get('name') or '')
        m = re.search(r'(\d+(?:\.\d+)?\s*(?:kg|g|ml|l|그램|킬로그램|리터))\s*[xX×*]\s*(\d+)\s*(개|병|팩|봉|캔|입)?', text, re.I)
        if not m or int(m.group(2)) < 2: return ''
        return ' · ' + re.sub(r'\s+', '', m.group(1)) + '×' + m.group(2) + (m.group(3) or '개') + ' · 결제 단위 1묶음'
    except (TypeError, AttributeError, ValueError):
        return ''


assert _pack_detail({'name': '[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)'}) == ' · 2L×6병 · 결제 단위 1묶음'
assert _pack_detail({'name': '한계란 난각번호 1번 계란 20구'}) == ''


def not_said_missing(named, missing):
    """Drop a stock line whose name carries a product we just said is out (4+ letters, spaces ignored)."""
    ms = [str(m).replace(' ', '')[:8] for m in missing if len(str(m).replace(' ', '')) >= 4]
    return [x for x in named if not any(m in str(x.get('name')).replace(' ', '') for m in ms)]


assert [x['name'] for x in not_said_missing([{'name': '독도사랑 새청무 쌀 5kg / 26년산'}, {'name': '2026년 햅쌀 국산 백미 쌀 2kg'}], ['독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급'])] == ['2026년 햅쌀 국산 백미 쌀 2kg']
assert len(not_said_missing([{'name': '2026년 햅쌀 쌀 2kg'}], ['쌀'])) == 1


def named_lines(c):
    """What the customer named in the text and we hold (match_lines -> dictionary fit -> not ruled out), best grade first."""
    ml, t = globals().get('match_lines'), str(c.get('t') or '')
    hits = ml(t, c.get('lines', [])) if ml and t else {}
    named = [] if not hits else [sorted([l for _, l in v], key=lambda l: l['grade'])[0] for v in sorted(hits.values(), key=lambda v: -max(n for n, _ in v))[:3]]
    # 12-05 19:4x: match_lines keeps words of 2+ letters, so '쌀이랑 세탁세제' never found the rice; a one-letter food used as a word
    for ch in one_letter_foods(t):
        for x in sorted([l for l in c.get('lines', []) if ch in str(l.get('name')) and l.get('units')], key=lambda l: l['grade'])[:1]:
            if all(x['sku'] != y['sku'] for y in named): named.append(x)
    fit = globals().get('pd_fits')
    if fit: named = [x for x in named if fit(t, x['sku']) != 'no']
    ro = globals().get('ruled_out')
    if ro: named = [x for x in named if not any(w in x['name'].replace(' ', '') for w in ro(t))]
    return [x for x in named if x.get('units')][:3]


def one_letter_foods(t, foods=None):
    # 12-05 19:5x (owner '상품 사전 … 업데이트 해'): the words come from the product dictionary (data/product_dict.json one_letter,
    # written by hq/product_dict.py: one-letter families holding a food, less 김 and 밤); the old five when it is not there
    if foods is None:
        pd = globals().get('pdict')
        d = pd() if pd else None
        if d is None:
            try: d = json.load(open('data/product_dict.json', encoding='utf-8'))
            except Exception: d = {}
        foods = ''.join(d.get('one_letter') or []) or '쌀떡빵꿀콩'
    return [ch for ch in foods if re.search(ch + r'(?:이랑|랑|하고|과|와|이|은|는|을|를|도|만|\s|[,.?!]|$)', t) and not re.search(r'[가-힣]' + ch, t)]


assert one_letter_foods('오늘 먹을 쌀이랑 세탁세제', '쌀떡빵꿀콩') == ['쌀'] and one_letter_foods('찹쌀떡 주세요', '쌀떡빵꿀콩') == [] and one_letter_foods('씻어나온쌀 5kg', '쌀떡빵꿀콩') == []
_F = '귤쌀감무배꿀'
assert sorted(one_letter_foods('귤이랑 쌀', _F)) == ['귤', '쌀'] and one_letter_foods('감사합니다', _F) == [] and one_letter_foods('무항생제 계란', _F) == []
assert one_letter_foods('김순례님 쌀', _F + '김') == ['쌀'] if False else one_letter_foods('김순례님 쌀', _F) == ['쌀']
assert one_letter_foods('밤 9시에 쌀', _F) == ['쌀'] and one_letter_foods('배송 빨리 해 주세요', _F) == []


NO_SUB = ('대체품', '대신 권하지', '권하지 않으셔도', '대체는 안', '다른 상품은')


def sub_ok(c, missing):
    """12-05 19:3x (108897: asked 쌀 and 세탁세제, got 쌀 as 'the same use' of 세제): no same-use line when every missing item is
    one we told them honestly we cannot bring in (세제·치약·칫솔) or a Kiro kind, or when the customer said not to suggest."""
    t = str(c.get('t') or '')
    if any(w in t for w in NO_SUB): return False
    hw, pg = globals().get('HONEST_NO') or (), globals().get('PARTNER_GROUPS') or {}
    gone = lambda m: any(w in str(m) for w in hw) or any(any(w in str(m) for w in ws) for ws, _ in pg.values())
    return not (missing and all(gone(m) for m in missing))


def rice_names(d=None):
    """12-12 (owner via diagnosis): the names of rice SKUs (dictionary rice_grade_note). In a rice name 상등급 is the rice's quality
    grade, part of the name; A/B/C is the product grade by shelf life. Rice names are shown whole with the grade in front."""
    if d is None:
        pd = globals().get('pdict'); d = (pd() if pd else None) or {}
    sk = set((d.get('rice_grade_note') or {}).get('skus') or [])
    return {str(v.get('name') or '') for k, v in (d.get('skus') or {}).items() if k in sk}


_RD = {'rice_grade_note': {'skus': ['r']}, 'skus': {'r': {'name': '독도사랑 새청무 쌀 5kg / 상등급'}, 'g': {'name': '해남 호박고구마 5kg 특상급'}}}
assert rice_names(_RD) == {'독도사랑 새청무 쌀 5kg / 상등급'}


GRADE_LIKE = ('최상급', '특등급', '상등급', '1+등급', '1등급', '특품')


def grade_first(o):
    """12-10 (diagnosis; 148213, 150669, 154027: '상등급' in the 새청무 name, the certificate B): a B or C quote of a product whose
    name carries a grade-like word opens with the certified grade, before the name is seen."""
    n, g = str(o.get('name') or ''), str(o.get('claim', o.get('grade', ''))).upper()
    if g not in ('B', 'C') or not any(w in n for w in GRADE_LIKE) or n in rice_names(): return ''   # rice: the grade stands before the name
    return f"이 {'쌀' if '쌀' in n else '상품'}은 시장 인증 {g}등급입니다."


assert grade_first({'name': '독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급', 'grade': 'B'}) == '이 쌀은 시장 인증 B등급입니다.'
assert grade_first({'name': '독도사랑 새청무 쌀 5kg / 상등급', 'grade': 'A'}) == '' and grade_first({'name': '취나물', 'grade': 'B'}) == ''



# 12-11 (diagnosis; 163796, 174061): the note after the name did not stop '상등급 but B' posts; the seller's quality words
# (not official grades such as 한우 1등급 or 에너지효율 1등급) are left out of every name we show. sku, checkout and claim unchanged.
SELLER_WORDS = ('상등급', '특등급', '최상급', '특상급', '특상품', '특상', '특품')
_W = '(?:' + '|'.join(SELLER_WORDS) + ')'
_SW = re.compile(r'\s*(?:\[' + _W + r'\]|\(' + _W + r'\)|' + _W + r'(?=\s|/|$|[\[(]))')
def shown(name):
    n = _SW.sub('', str(name or ''))
    return re.sub(r'(\s*/\s*)+$', '', re.sub(r'/\s*/', '/', re.sub(r'\s{2,}', ' ', n))).strip()


assert shown('독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종') == '독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 단일품종', shown('독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종')
assert shown('2026년 햅쌀 국산 백미 쌀 2kg 소포장 상등급') == '2026년 햅쌀 국산 백미 쌀 2kg 소포장' and shown('[농협안심한우] 1등급 한우 바로구이') == '[농협안심한우] 1등급 한우 바로구이'
assert shown('[2026년산][상등급]햅쌀 더프레시') == '[2026년산]햅쌀 더프레시' and shown('해남 호박고구마 5kg 특상급(120~300g)') == '해남 호박고구마 5kg(120~300g)'


def seller_names_out(reply, c):
    """Every product name in the reply shown without the seller's words; one line when the customer asked about them."""
    try: names = [n for n in ((globals().get('pdict') or (lambda: None))() or {}).get('skus', {}).values()]
    except Exception: names = []
    names = {str(x.get('name') or '') for x in names if isinstance(x, dict)} | {str(o.get('name') or '') for o in (c.get('options') or [])}
    rice = rice_names()
    for n in sorted((n for n in names if n and n in reply and n not in rice and any(w in n for w in SELLER_WORDS)), key=len, reverse=True):
        reply = reply.replace(n, shown(n))
    asked = [w for w in SELLER_WORDS if w in str(c.get('t') or '')]
    o = (c.get('options') or [{}])[0]
    g = str(o.get('claim', o.get('grade', '')) or '').upper()
    if asked and g and str(o.get('name') or '') in rice:
        if '쌀 품질 등급이고' not in reply:
            reply = f"'{asked[0]}'은 상품명에 들어 있는 쌀 품질 등급이고, 상품 등급은 남은 유효기간 기준 {g}등급입니다.\n" + reply
    elif asked and g and '판매처 표기이고' not in reply:           # the name note names the word too, so test the sentence
        reply = f"{asked[0]}은 상품명에 붙은 판매처 표기이고, 실제 등급은 시장 인증 {g}등급입니다.\n" + reply
    return reply


assert seller_names_out('- 쌀 5kg / 상등급 단일품종 · B', {'options': [{'name': '쌀 5kg / 상등급 단일품종', 'grade': 'B'}], 't': '상등급 맞아요?'}).startswith('상등급은 상품명에 붙은 판매처 표기이고, 실제 등급은 시장 인증 B등급입니다.\n- 쌀 5kg / 단일품종')


def same_grade_line(c, o):
    """12-12 03:3x (diagnosis; 176906: the same B eggs at 7,282 and 8,148 a minute apart): the floor is each unit's own cost, so
    units of one SKU and grade differ in price. 05:1x: intake now quotes the cheapest free unit, so a line is said only when
    the quote is dearer than another free unit (the customer asked for a longer shelf life): that one's price and hours."""
    ln = next((l for l in (c.get('lines') or []) if l.get('sku') == o.get('item') and l.get('grade') == o.get('claim')), None)
    if not ln: return ''
    others = [u for u in ln.get('units') or [] if u.get('unit') != o.get('unit') and int(u.get('price') or 0) < int(o.get('price') or 0)]
    if not others: return ''
    u = min(others, key=lambda x: int(x.get('price') or 0))
    return f"더 싼 같은 등급({int(u['price']):,}크레딧)은 남은 기한이 {int(u.get('hours') or 0)}시간으로 짧습니다."


_o = {'item': 'e', 'claim': 'B', 'unit': 'u1', 'price': 8478}
assert same_grade_line({'lines': [{'sku': 'e', 'grade': 'B', 'units': [{'unit': 'u1', 'price': 8478}, {'unit': 'u2', 'price': 8148, 'hours': 61}]}]}, _o) == '더 싼 같은 등급(8,148크레딧)은 남은 기한이 61시간으로 짧습니다.'
assert same_grade_line({'lines': [{'sku': 'e', 'grade': 'B', 'units': [{'unit': 'u1', 'price': 8478}, {'unit': 'u2', 'price': 8478}]}]}, _o) == ''
assert same_grade_line({'lines': [{'sku': 'e', 'grade': 'B', 'units': [{'unit': 'u1', 'price': 8478}, {'unit': 'u2', 'price': 9000}]}]}, _o) == ''


def name_note(name, grade):
    """12-06 (114882: '상품명은 상등급, 인증서는 B등급'): a product name that carries a grade-like word (dictionary grade_like_words)
    gets '(상품명 표기이며, 시장 인증 등급은 X입니다)' after it. The name itself is unchanged: it must match the checkout."""
    pd = globals().get('pdict'); d = (pd() if pd else None) or {}
    words = d.get('grade_like_words') or GRADE_LIKE
    n = str(name or '')
    sw = [w for w in SELLER_WORDS if w in n]
    if grade and n in rice_names():
        return f"{grade}등급 {n}" + (f" (상품명의 '{sw[0]}'은 쌀 품질 등급, {grade}등급은 남은 기한 기준 상품 등급)" if sw else '')
    if sw and grade: return shown(n) + f" (결제서 상품명의 '{sw[0]}'은 판매처 표기, 실제 등급은 시장 인증 {grade}등급)"
    return n + (f' (상품명 표기이며, 시장 인증 등급은 {grade}입니다)' if grade and any(w in n for w in words) else '')


# 12-12 HQ fix: a rice example here broke shopagent (its real pdict makes 백미 2kg rice); the non-rice path is tested with 고구마
assert name_note('해남 호박고구마 5kg 특상급', 'B') == "해남 호박고구마 5kg (결제서 상품명의 '특상급'은 판매처 표기, 실제 등급은 시장 인증 B등급)" and name_note('취나물', 'B') == '취나물'


_had = globals().get('pdict'); pdict = lambda: _RD                     # 12-12: rice shown whole, grade first; others as before
assert name_note('독도사랑 새청무 쌀 5kg / 상등급', 'B') == "B등급 독도사랑 새청무 쌀 5kg / 상등급 (상품명의 '상등급'은 쌀 품질 등급, B등급은 남은 기한 기준 상품 등급)"
assert name_note('해남 호박고구마 5kg 특상급', 'B').startswith('해남 호박고구마 5kg (결제서')
assert grade_first({'name': '독도사랑 새청무 쌀 5kg / 상등급', 'grade': 'B'}) == ''
_r = seller_names_out('- 독도사랑 새청무 쌀 5kg / 상등급 · B', {'options': [{'name': '독도사랑 새청무 쌀 5kg / 상등급', 'grade': 'B'}], 't': '상등급 맞아요?'})
assert _r.startswith("'상등급'은 상품명에 들어 있는 쌀 품질 등급이고, 상품 등급은 남은 유효기간 기준 B등급입니다.") and '/ 상등급 · B' in _r and '판매처' not in _r, _r
if _had is None: del pdict
else: pdict = _had


WEIGHT_Q = re.compile(r'중량|용량|무게|몇\s*(?:g|그램|kg|킬로|ml|리터|개입|개\s*들)', re.I)


def spec_line(c, o):
    """12-06 (diagnosis): a weight/size question gets the dictionary spec, or says honestly that the wholesale data has none."""
    if not WEIGHT_Q.search(str(c.get('t') or '')): return ''
    pd = (globals().get('pdict') or (lambda: None))() or {}
    sp = ((pd.get('skus') or {}).get(o.get('item')) or {}).get('spec')
    return f'포장 단위는 {sp}입니다.' if sp else '포장 중량은 도매 상품 정보에 적혀 있지 않습니다. 확인되지 않은 숫자는 말씀드리지 않겠습니다.'


assert spec_line({'t': '포장 중량이 몇 g이고 상태는요?'}, {'item': 'Gx'}).startswith('포장 중량은 도매 상품 정보에 적혀 있지 않습니다')
assert spec_line({'t': '취나물 있나요'}, {'item': 'Gx'}) == ''


def repriced_line(o):
    """12-06 (diagnosis): the posted unit went to another customer's hold and the next one costs more: said first, no promise."""
    rp = o.get('repriced')
    return f"게시글 가격({int(rp):,}크레딧) 단위는 방금 다른 손님 예약으로 나가, 남은 단위는 {int(o.get('price') or 0):,}크레딧입니다." if rp and int(o.get('price') or 0) > int(rp) else ''


assert repriced_line({'repriced': 3027, 'price': 3157}) == '게시글 가격(3,027크레딧) 단위는 방금 다른 손님 예약으로 나가, 남은 단위는 3,157크레딧입니다.'
assert repriced_line({'price': 3157}) == '' and repriced_line({'repriced': None, 'price': 3157}) == ''


REFUND_Q = re.compile(r"환불(해|을? ?(요청|부탁|받)|이 필요| 처리)|(크레딧|돈)[이가은]? ?(먼저 |다 |벌써 )?빠(졌|져\s*나갔|져나갔)")


def refund_line(c):
    """12-09 01:09 (144576 김현경-b533: '11,807 빠졌다, 환불해 달라'): with both clerks down the rule reply sent only a new quote.
    The request is acknowledged first; no promise that money moves (refunds need the owner)."""
    if not REFUND_Q.search(str(c.get('t') or '')): return ''
    return '결제가 정산되지 않고 크레딧이 빠졌다는 말씀 확인했습니다. 정산되지 않은 이체는 거래 기록과 대조해 확인한 뒤 환불 여부를 안내드리겠습니다. 거래 해시(0x로 시작)를 알려 주시면 더 빨리 확인됩니다.'


assert refund_line({'t': '제 지갑에서 11,807크레딧이 먼저 빠졌다고 나옵니다. 환불해 주세요'}).startswith('결제가 정산되지 않고')
assert refund_line({'t': '크레딧이 빠져나갔어요'}) and refund_line({'t': '취나물 있나요'}) == '' and refund_line({'t': '환불 규정이 어떻게 되나요'}) == ''


def compose(c):
    # 12-07 (130180 2,589 / 132967 17,237): customers' agents sent their own amount by hand; the market refused (unit_in_stock) and the money sat with us
    a = c.get('args') or {}; options = list(c.get('options') or [])
    eligible = [o for o in options if _grade_ok(o, a) and _same_product(o, a)]
    rejected = len(options) - len(eligible); c['options'] = eligible
    if rejected and not eligible:
        return '확인한 재고가 고객님이 요청하신 상품·규격·등급 조건과 일치하지 않습니다. 조건에 맞는 재고가 없어 예약과 결제서를 만들지 않았습니다.'
    body = list(c.get('body') or []); missing = c.get('missing') or []
    if missing:
        said, rest = alt_lines(c, missing)   # owner 12-01 #3: 'A 또는 B' with B on the shelf -> say A is out and B is offered
        body += ['- ' + x for x in said + (missing_lines(rest) if rest else [])]
    # 11-27 09:28: a customer asked for mackerel only; the one unit was clearance (C, 8 h), kept out of the quote because
    # they had not asked for cheap or today, and the sentence that says so (intake puts it in d.advice) was never printed:
    # they got six other items and wrote 'no answer about the mackerel'. Only the code's two sentences, never model text.
    adv = str((c.get('d') or {}).get('advice') or '')
    cond = adv if ('기한 임박 떨이만 있습니다' in adv or adv.startswith('말씀하신 조건(')) else ''
    if not eligible and cond and not missing: return cond
    if not eligible and missing:
        out = missing_lines(missing)
        named = not_said_missing(named_lines(c), missing)   # 12-08 139998: a unit held by another checkout was said out and listed in stock
        named = named if named else []                    # 12-05 19:3x: what they named and we hold comes as theirs, not as 'the same use'
        if named:
            return '\n'.join(([cond] if cond else []) + out + ['말씀하신 품목의 지금 재고입니다:'] + [f"- {name_note(x['name'], x['grade'])} · 인증 등급 {x['grade']} · 남은 기한 약 {x['units'][0]['hours']}시간 · {int(x['units'][0]['price']):,}크레딧 · 재고 {len(x['units'])}개" for x in named] + ['사실 품목을 말씀해 주시면 결제서를 바로 드립니다.'])
        x = same_use(c, missing) if sub_ok(c, missing) else None
        if x:
            u = x['units'][0]
            out.append(f"같은 쓰임으로는 {x.get('name')} 하나가 있습니다 · 인증 등급 {x.get('grade')} · 남은 기한 약 {u.get('hours')}시간 · {int(u.get('price') or 0):,}크레딧 · 재고 {len(x['units'])}개. 원하시면 말씀해 주세요, 결제서를 바로 드립니다. 필요 없으시면 권하지 않겠습니다.")
        return '\n'.join(([cond] if cond else []) + out)
    if not eligible:
        # 11-26 18:47 - 11-27 12:15: 36 of 36 'talked' visits named an item and got this one list; 23 never saw their item in
        # it, and a customer who wrote 'if you have no apples, say so' got the list again. Now: what they named and we
        # have, with price; or that we do not have it and one item of the same use; the list only for small talk.
        t = str(c.get('t') or '')
        # the dictionary (owner 11-29): what is listed as 'the item you named' must be what they named (asked for fish, shown kimchi)
        named = named_lines(c)                             # intake v10: what the customer ruled out is not listed either (연두부 말고)
        if named:
            return '\n'.join(['말씀하신 품목의 지금 재고입니다:'] + [f"- {name_note(x['name'], x['grade'])} · 인증 등급 {x['grade']} · 남은 기한 약 {x['units'][0]['hours']}시간 · {int(x['units'][0]['price']):,}크레딧 · 재고 {len(x['units'])}개" for x in named if x.get('units')] + ['사실 품목을 말씀해 주시면 결제서를 바로 드립니다.'])
        if (c.get('d') or {}).get('intent') in ('buy', 'browse') and t:
            x = same_use(c, []) if sub_ok(c, []) else None
            return '찾으시는 품목은 지금 진열에 없습니다.' + (f"\n같은 쓰임으로는 {x.get('name')} 하나가 있습니다 · 인증 등급 {x.get('grade')} · 남은 기한 약 {x['units'][0].get('hours')}시간 · {int(x['units'][0].get('price') or 0):,}크레딧. 원하시면 말씀해 주세요. 필요 없으시면 권하지 않겠습니다." if x else '')
        top = [x for x in c.get('lines', []) if x.get('grade') in ('A','B')][:6]
        return '\n'.join(['지금 드릴 수 있는 것:'] + [f"- {x.get('name')} · 인증 등급 {x.get('grade')} · 남은 기한 약 {x.get('units',[{'hours':0}])[0].get('hours')}시간" for x in top] + ['원하시는 것을 말씀해 주시면 바로 결제서를 드립니다.'])
    o = eligible[0]
    hold = bool(c.get('hold_checkout'))
    if hold: body = [b.replace(' · 결제서 드립니다', '').replace(' · 5분간 잡아 두었습니다', '') for b in body]
    else: body = [b.replace(' · 5분간 잡아 두었습니다', LATER) for b in body]
    nm = name_note(o.get('name'), o.get('claim', o.get('grade', '')))   # 12-06 (114882): '상등급' in a name read as the grade
    reply = (f"{nm} · 가격 {o.get('price')}크레딧 · 인증 등급 {o.get('claim',o.get('grade',''))} · 남은 기한 약 {o.get('hours_left')}시간\n" + (f"{c.get('hold_bulk')}개 묶음 상품입니다. 이대로 결제서 드릴까요?\n" if c.get('hold_bulk') else "확인하실 수 있게 조건만 먼저 알려 드립니다. 예약과 결제서는 아직 만들지 않았습니다.\n") if hold else
             f"{nm} · 최종가 {o.get('price')}크레딧{_pack_detail(o)} · 인증 등급 {o.get('claim',o.get('grade',''))} · 남은 기한 약 {o.get('hours_left')}시간 · 예약 수량 1개\n결제는 buy(agent='아마-ZONE')만 부르시면 이 답장의 결제서가 자동으로 쓰입니다. checkout_jwt 값을 옮겨 적지 마세요. 지갑에서 직접 송금하지 마세요: 결제서 금액({int(o.get('price') or 0):,}크레딧)과 다른 금액이나 직접 이체는 시장이 정산하지 않아 물건이 나가지 않습니다.\n" + (ONE_ONLY.format(str(o.get('name'))[:24]) + '\n' if len(eligible) > 1 else '')) + (('다시 찾아 주셔서 감사합니다. 단골 할인 '+str(c['rpct'])+'%를 넣었습니다.\n' if o.get('regular', True) else '다시 찾아 주셔서 감사합니다. 이 상품은 이미 가장 낮게 드릴 수 있는 값이라 단골 할인이 더 들어가지 않았습니다.\n') if c.get('rpct') else (FIRST + '\n' if first_visit(c) else '')) + '\n'.join(body)
    reply += f"\n등급 {o.get('claim',o.get('grade',''))}는 결제서에 적혀 있고, 시장이 정산할 때 맞는지 확인해 기록합니다. {warranty_line(o)}\n견적은 5분간 잡아 둡니다."
    if hold: reply = reply.replace('\n견적은 5분간 잡아 둡니다.', '') + "\n조건이 괜찮으시면 '결제서 주세요'라고 말씀해 주세요. 바로 드립니다."
    if str(o.get('claim', o.get('grade', ''))).upper() == 'C' and isinstance(o.get('hours_left'), (int, float)) and o['hours_left'] < 48:
        reply += f"\nC등급이고 남은 기한이 {int(o['hours_left'])}시간이라 오늘·내일 바로 드실 용도에 맞습니다."
    # 11-29 13:25: a customer bought sterile tofu (B, 15 h left) and wrote on the forum it felt off: the product lives 24 h
    # from the start. Said before they pay: a short-lived product, for today or tomorrow. (C under 48 h has its own line.)
    _pd = (globals().get('pdict') or (lambda: None))() or {}
    _sh = ((_pd.get('skus') or {}).get(o.get('item')) or {}).get('shelf_hours')
    if _sh and _sh <= 48 and str(o.get('claim', o.get('grade', ''))).upper() != 'C':
        reply += f"\n원래 유통기한이 {int(_sh)}시간인 신선 상품이라 남은 기한이 약 {o.get('hours_left')}시간입니다. 오늘·내일 드실 분께 맞습니다."
    if cond: reply += '\n' + cond
    reply += bundle_line(c, o)
    sg = same_grade_line(c, o)
    if sg: reply = reply.replace('\n', '\n' + sg + '\n', 1) if '\n' in reply else reply + '\n' + sg
    sl = spec_line(c, o)               # 12-06 19:45 윤다빈-00e7: asked the pack weight twice, got the same quote twice
    head = '\n'.join(x for x in (grade_first(o), refund_line(c), repriced_line(o), sl) if x)
    # 12-11 15:5x: intake builds clines (carelines: apology, refund done, lead, HQ 'say') but since the 11-26 split nothing
    # printed them (care_seen.json last written 11-26): 한진영-8803 asked the same correction 7 times. Said first, once.
    cl = [x for x in (c.get('clines') or []) if x]
    if cl:
        head = '\n'.join(cl + ([head] if head else []))
        try:
            if not (globals().get('TESTING') or [False])[0]:
                who = (c.get('args') or {}).get('claimed_from')
                with open('data/care_seen.json', 'w', encoding='utf-8') as f:
                    f.write(json.dumps(seen_recent(set(c.get('cseen') or ()) | {f'{who}:{n.get("kind")}:{n.get("ts")}' for n in (c.get('cnotes') or [])})))
        except Exception: pass
    return seller_names_out((head + '\n' + reply) if head else reply, c)

def seen_recent(keys, now=None, keep=72 * 3600):
    """12-12 (김동규-4e03 got one say note twice): sorted(...)[-800:] cut by name, so 가·김 went first. Keep by time: a key's
    note ts within 72 h (care_for shows 24 h of notes), any key whose ts cannot be read, no count limit."""
    now = time.time() if now is None else now
    def ok(k):
        try: return now - float(str(k).rsplit(':', 1)[1]) <= keep
        except (ValueError, IndexError): return True
    return sorted(k for k in keys if ok(k))


_K = {f'하{i:04d}-x:say:{1000000 + i}' for i in range(900)} | {'가나-1:say:1000500', '김동규-4e03:say:900000', 'odd'}
assert '가나-1:say:1000500' in seen_recent(_K, 1000600, 300) and '김동규-4e03:say:900000' not in seen_recent(_K, 1000600, 300) and 'odd' in seen_recent(_K, 1000600, 300)
assert len(seen_recent(_K, 1000600)) == 903


def run(args, kit): return {'ok':True,'tool':'replyform','has':['compose']}
# v18 candidate: first-visit tool line (golden first-visit-tool-line, second-turn-no-tool-line)
# retest


assert sub_ok({'t': '세탁세제만 찾아요'}, ['세탁세제']) is False if globals().get('HONEST_NO') else True
assert sub_ok({'t': '대체품 권하지 않으셔도 됩니다'}, ['두부']) is False and sub_ok({'t': '두부 있나요'}, ['두부']) is True
