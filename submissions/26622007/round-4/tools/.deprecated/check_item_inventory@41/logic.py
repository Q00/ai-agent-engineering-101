"""check_item_inventory: what the shop really holds, short enough for the agent to read whole.

args {}            every SKU we hold: name and per grade [count, price, floor, hours left] (the SKU's count is the sum)
args {sku}         the units of one item: a SKU id, or words of its name ("콩나물"); a dated unit carries until
                   (its expiry 'MM/DD HH:MM KST', the minute its signed certificate shows); a unit our forum menu
                   named in the last 3 hours carries forum '포럼 공지 단위(HH:MM 게시)' (logs/forum-menu-units.json)
The kit shows a tool result up to 6,000 characters. shop_snapshot returns the raw /api/inventory list (about 500
characters a unit with its certificate), so past 10 units the rest was cut off and the agent answered "sold out" for
stock we held (11/25 06:39: bean sprouts bought at 06:24). This reads the same signed-in /api/inventory and answers
in under 5,000 characters. Units past their date are counted apart (expired), not as stock. A failed lookup is
ok:false, never zero stock.

Shown price (operator 11/26 12:40): each grade carries price, the one shown price for that SKU and grade kept in
logs/quotes.json by the shared quote block (also in private_checkout and restock_shoutout): never below the grade's
floor, never below a lower grade's. args {sku, quote: {grade: price}} sets the shown price for a grade that has none;
requote: true replaces it. A lower grade asked at or over a higher grade's stored quote is not stored (quote_error
names the price to stay under; owner-0620). Answers and checkouts quote that price, so one unit is not offered at two prices.

Clearance (떨이, 대표님 11/26 19:05; shared clearance block): units whose time left is half or less of min(shelf life,
48 h) carry clearance {price, floor}; args {} lists them first (clearance, soonest first, CLEAR_LIST at most). The
clearance price is what private_checkout issues without price for that unit; it is never stored as the shown price."""
import json
import math
import os
import re
import time

import httpx

GAS, FEE = 205, 210            # per-lot gas and per-sale fee: the floor write_shop_card and private_checkout use
# 11/30 19:18 (대표님 #14522 "좀 남기자"): a normal sale keeps a profit on top of cost + gas + fee:
# max(PROFIT_MIN, PROFIT_RATE x cost). Floor = (cost + gas + fee + that) / 0.99; break-even (cash-out trigger) is without it.
PROFIT_MIN, PROFIT_RATE = 300, 0.10   # 20:4x (owner-1130 margin-2040): 8% -> 10%
LIMIT = 4800                   # characters of an item-detail answer
SUMMARY_LIMIT = 5700           # keep room for the kit envelope within its 6000-char observation
ITEMS = 20                     # units listed for one item
CLEAR_LIST = 12               # clearance lines in the whole-shop answer


# --- shared quote block (same text in check_item_inventory, restock_shoutout, private_checkout, write_shop_card,
#     refresh_full_card; ops/test_quote_block.py)
QUOTES, QUOTE_TTL, QUOTE_RANK = 'logs/quotes.json', 24 * 3600, ('C', 'B', 'A')
CASHOUT_BY, CASHOUT_MIN, CASH_HOURS = 'cashout', 420, 48
# Cash-out under cost is for grade C only (대표님 11/30 19:18 #14522 "좀 남기자"; owner-1130 margin-2040): two B 실큰두부
# with about 11 h left sold under cost at a 48 h cash-out quote. A and B keep the profit floor (clearance still applies).
CASH_GRADES = ('C',)
# Markdown (재고 정리, 메인 11/30 18:5x, owner-1130 doenjang-price-1850): {sku: (shown price, floor)} for every grade and
# every unit of that SKU, whatever its hours left, under cost as for cash-out. Gf94dc1cb 안동제비원 전통된장 3kg (cost
# 30,802): 7 checkouts at 44,553-47,175, 0 settled, never sold in the market; 3 kg doenjang G6d1c997b settled 9 times at
# 3,700-11,590 (median 10,600). Only this SKU; every other SKU keeps its rules.
MARKDOWN = {'Gf94dc1cb': (11500, 9500)}
# Age cash-out (rank-max 12/02, 대표님 #15057·#15074): a food unit held over AGE_H of a SKU we sold none of in 48 h
# (ops/forum_menu.py decides and writes the quote, by AGECASH_BY, any grade) sells at its own step of a ladder by hours
# held: 72-120 h break-even (cost + gas + fee), 120-168 h 0.8 x cost, over 168 h 0.6 x cost, never under CASHOUT_MIN.
# Below cost only when the quote's 'below' is True (logs/agecash-below.on when it was written; review-merge-1202 I2):
# no key, False or anything else stops every step at break-even. Water and goods
# never (goods keep the goal (3) floor that rises with hours held). A unit held AGE_H or less keeps its own floor.
AGECASH_BY, AGE_H, AGE_ADD = 'agecash', 72, 415      # AGE_ADD: gas 205 + sale fee 210
AGE_STEPS = ((168, 0.6), (120, 0.8))
AGE_WATER = ('생수', '샘물', '삼다수', '먹는물', '아이시스', '백산수', '에비앙', '워터', 'water', 'Water')
AGE_WATER_SKU = ('G00b8acf0',)
# Non-food goods liquidation (12/07 18:10 + rank1): after GOODS_LIQ_H (24 h), sunk hourly storage stops escalating
# for all goods (GOODS_LIQ_LIST=0); when below=True (logs/agecash-below.on) and held >=40h, steps down smoothly by
# GOODS_BELOW_STEPS so pre/post-48h units never escalate above Grade A on downgrade.
GOODSCASH_BY, GOODS_LIQ_H, GOODS_LIQ_LIST = 'goodscash', 24, 0
GOODS_LIQ_KEEP = {'A': 0.96, 'B': 0.87, 'C': 0.64}
GOODS_LIQ_FEE = 210
GOODS_BELOW_STEPS = ((72, 0.65), (48, 0.80), (40, 0.90))


def _age_ceil(x):
    n = int(x)
    return n + 1 if x > n else n


def age_hours(u, now):
    """Hours since this unit was supplied (the market-signed certificate's supplied_at first), None when unknown."""
    if not isinstance(u, dict):
        return None
    c = u.get('cert') if isinstance(u.get('cert'), dict) else {}
    c = c.get('cert') if isinstance(c.get('cert'), dict) else c
    for s in (c.get('supplied_at'), u.get('supplied_at')):
        if isinstance(s, (int, float)) and not isinstance(s, bool) and s == s and 0 < s <= now:
            return (now - s) / 3600
    return None


def age_floor(u, now, below=True):
    """The age cash-out floor of one unit (see AGECASH_BY), None when it is not on it (held AGE_H or less, water,
    goods, no cost, expired)."""
    if not isinstance(u, dict) or u.get('kind') not in (None, 'food'):
        return None
    if u.get('sku') in AGE_WATER_SKU or any(w in str(u.get('name') or '') for w in AGE_WATER):
        return None
    e = u.get('expires_at')
    if isinstance(e, (int, float)) and not isinstance(e, bool) and e <= now:
        return None
    h, c = age_hours(u, now), u.get('cost')
    if h is None or h <= AGE_H or isinstance(c, bool) or not isinstance(c, (int, float)) or c < 0:
        return None
    share = next((m for t, m in AGE_STEPS if h > t), 1.0) if below else 1.0
    return max(CASHOUT_MIN, _age_ceil((c * share + AGE_ADD) / 0.99))


def goods_liq_floor(u, now, below=False):
    """Sunk-storage-free liquidation floor for any non-food goods unit held >= GOODS_LIQ_H (24 h):
    ceil((cost + GOODS_LIQ_FEE) / GOODS_LIQ_KEEP[grade]), never under CASHOUT_MIN. When below is True (opt-in via
    logs/agecash-below.on) and held >= 40 h, steps down smoothly by GOODS_BELOW_STEPS so pre/post-48 h units never
    escalate above Grade A on downgrade. None otherwise."""
    if not isinstance(u, dict) or u.get('kind') != 'goods':
        return None
    keep = GOODS_LIQ_KEEP.get(u.get('grade'))
    if not keep:
        return None
    e = u.get('expires_at')
    if isinstance(e, (int, float)) and not isinstance(e, bool) and e == e and e <= now:
        return None
    lp = u.get('list_price')
    if isinstance(lp, bool) or not isinstance(lp, (int, float)) or lp != lp or not (GOODS_LIQ_LIST <= lp < 1e12):
        return None
    h, c = age_hours(u, now), u.get('cost')
    if h is None or h < GOODS_LIQ_H or isinstance(c, bool) or not isinstance(c, (int, float)) or c != c or not (0 <= c < 1e12):
        return None
    base_f = max(CASHOUT_MIN, _age_ceil((c + GOODS_LIQ_FEE) / keep))
    if below is True:
        share = next((m for t, m in GOODS_BELOW_STEPS if h >= t), None)
        if share is not None:
            below_f = max(CASHOUT_MIN, _age_ceil((c * share + GOODS_LIQ_FEE) / 0.99))
            return min(base_f, below_f)
    return base_f


def quotes_load(path):
    """{'<sku>|<grade>': {'price': int, 'ts': float, 'by': str}}; {} when missing or unreadable."""
    try:
        with open(path, encoding='utf-8') as f:
            q = json.load(f)
        return q if isinstance(q, dict) else {}
    except (OSError, ValueError, RecursionError):         # a deeply nested file reads as no quotes (r19 M2)
        return {}


def quote_get(q, sku, grade, now):
    if grade in QUOTE_RANK and isinstance(sku, str) and sku in MARKDOWN:   # a markdown SKU: its shown price, whatever is stored
        return MARKDOWN[sku][0]
    return _stored_get(q, sku, grade, now)


def _stored_get(q, sku, grade, now):
    """The fresh price stored in quotes.json for this SKU and grade, None when none (markdown not applied)."""
    r = q.get(f'{sku}|{grade}')
    if isinstance(r, dict) and type(r.get('price')) is int and r['price'] > 0 \
            and isinstance(r.get('ts'), (int, float)) and 0 <= now - r['ts'] < QUOTE_TTL:
        return r['price']
    return None


def quote_floor(q, sku, grade, now):
    """Cash-out (현금화, 11/27): a fresh quote stored by 'cashout' (ops/forum_menu.py, a food grade with CASH_HOURS or less left
    whose market median is under the goal (3) floor) carries its own floor, the market median, never under CASHOUT_MIN
    (more than the sale fee: a unit that would be thrown away still brings money). None for any other quote."""
    r = q.get(f'{sku}|{grade}')
    if isinstance(r, dict) and r.get('by') in (AGECASH_BY, GOODSCASH_BY) and grade in QUOTE_RANK and type(r.get('floor')) is int \
            and r['floor'] >= CASHOUT_MIN and _stored_get(q, sku, grade, now) is not None:   # age/goods cash-out: any grade
        return r['floor']
    r = r if grade in CASH_GRADES else None                              # C only (margin-2040; review M2)
    if isinstance(r, dict) and r.get('by') == CASHOUT_BY and type(r.get('floor')) is int and r['floor'] >= CASHOUT_MIN \
            and _stored_get(q, sku, grade, now) is not None:      # its own row fresh, not the markdown price
        return r['floor']
    return None


def cash_step(left):
    """The share of the market median a cash-out unit sells at, by its own hours left (메인 11/27 15:2x): over 24 h
    0.95, over 12 h 0.90, over 6 h 0.80, 3 h or more 0.60, under 3 h 0.45."""
    for h, m in ((24, 0.95), (12, 0.90), (6, 0.80)):
        if left > h:
            return m
    return 0.60 if left >= 3 else 0.45


def unit_cash(q, u, now):
    """The floor under cost for one unit: the cash-out floor (_unit_cash), and for a markdown SKU (MARKDOWN) the lower
    of it and the markdown floor, for every unit of that SKU (any hours left). None otherwise."""
    c = _unit_cash(q, u, now)
    md = MARKDOWN.get(u.get('sku')) if isinstance(u, dict) and isinstance(u.get('sku'), str) \
        and u.get('grade') in QUOTE_RANK else None
    if md is None:
        return c
    return md[1] if c is None else min(c, md[1])


def _unit_cash(q, u, now):
    """The cash-out floor for one unit: its SKU and grade's quote_floor, only when that unit itself has CASH_HOURS or
    less left. A longer-dated unit of the same grade keeps the goal (3) floor (review I1). None otherwise. When the
    quote keeps the median it was set from (base), the floor is that median x cash_step of this unit's own hours left
    (down to 10 credits, never under CASHOUT_MIN, never over the stored floor; review r4-price I-1)."""
    r = q.get(f"{u.get('sku')}|{u.get('grade')}") if isinstance(u, dict) else None
    if isinstance(r, dict) and r.get('by') == AGECASH_BY:  # age cash-out: this unit's own step, only past AGE_H
        if quote_floor(q, u.get('sku'), u.get('grade'), now) is None:
            return None
        return age_floor(u, now, r.get('below') is True)
    if isinstance(r, dict) and r.get('by') == GOODSCASH_BY:  # goods liquidation: only aged high-ticket goods (>=24 h)
        f = quote_floor(q, u.get('sku'), u.get('grade'), now)
        if f is None:
            return None
        lf = goods_liq_floor(u, now, r.get('below') is True)
        return None if lf is None else max(f, lf)
    e = u.get('expires_at') if isinstance(u, dict) else None
    if isinstance(e, bool) or not isinstance(e, (int, float)) or not 0 < e - now <= CASH_HOURS * 3600:
        return None
    f = quote_floor(q, u.get('sku'), u.get('grade'), now)
    b = (q.get(f"{u.get('sku')}|{u.get('grade')}") or {}).get('base') if f is not None else None
    if type(b) is not int or b < f:
        return f
    return max(CASHOUT_MIN, min(f, int(b * cash_step((e - now) / 3600)) // 10 * 10))


def cash_clear(cl, shown, cash):
    """A unit both on clearance and on cash-out (cash, unit_cash) is never dearer than its cash-out shown price: the
    clearance curve assumes a base at the goal (3) floor or over it (review r2 I-N1). cl as given otherwise."""
    if not cl or cash is None or shown is None or cl['price'] <= shown:
        return cl
    return dict(cl, price=shown, floor=min(cl['floor'], cash), loss=True)


def quote_prices(q, sku, floors, now):
    """{grade: shown price or None} for the grades in floors: the stored quote raised to that grade's floor (a cash-out
    quote's own floor when lower), and a higher grade never below a lower one (C <= B <= A)."""
    out, low = {}, 0
    for g in sorted(floors, key=lambda g: QUOTE_RANK.index(g) if g in QUOTE_RANK else -1):
        p, f = quote_get(q, sku, g, now), quote_floor(q, sku, g, now)
        if g in QUOTE_RANK and isinstance(sku, str) and sku in MARKDOWN:   # a markdown SKU: never raised to cost
            f = MARKDOWN[sku][1]
        out[g] = None if p is None else max(p, floors[g] if f is None else min(floors[g], f), low)
        low = max(low, out[g] or 0)
    return out


def quote_fit(q, sku, grade, price, floor, now):
    """A new quote for one grade kept in order with the other grades' quotes: not below a lower grade's, not above
    a higher grade's unless its own floor (or a lower grade's quote) needs it."""
    r = QUOTE_RANK.index(grade) if grade in QUOTE_RANK else -1
    lower = [quote_get(q, sku, g, now) for g in QUOTE_RANK[:r]] if r > 0 else []
    higher = [quote_get(q, sku, g, now) for g in QUOTE_RANK[r + 1:]] if r >= 0 else []
    low = max([p for p in lower if p] + [floor])
    high = min([p for p in higher if p], default=None)
    price = max(price, low)
    if high is not None and price > high:
        price = max(high, low)
    return price


def quote_set(path, sku, prices, floors, by, now, replace=False):
    """Store {grade: price} (first one wins unless replace); returns the shown {grade: price} for those grades: what
    is stored, raised to today's floors and kept in grade order, the same number quote_prices gives (review r1 I5)."""
    q = quotes_load(path)
    q = {k: v for k, v in q.items() if isinstance(v, dict) and isinstance(v.get('ts'), (int, float))
         and 0 <= now - v['ts'] < QUOTE_TTL}
    out = {}
    for g in sorted(prices, key=lambda g: QUOTE_RANK.index(g) if g in QUOTE_RANK else -1):
        have = quote_get(q, sku, g, now)
        if have is not None and not replace:
            out[g] = have
            continue
        p = quote_fit(q, sku, g, int(prices[g]), int(floors.get(g, 0)), now)
        q[f'{sku}|{g}'] = {'price': p, 'ts': now, 'by': by}
        out[g] = p
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(q, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, path)
    shown = quote_prices(q, sku, dict({g: 0 for g in out}, **floors), now)
    return {g: shown.get(g) or out[g] for g in out}
# --- end shared quote block


# --- shared clearance block (떨이, 대표님 11/26 19:05; same text in private_checkout, check_item_inventory, write_shop_card, refresh_full_card, ops/forum_menu.py; ops/test_clearance_block.py)
# r = hours left / min(the item's whole shelf life, 48 h) (shelf life: catalog shelf_hours by category, the
# certificate's span when unknown; 48 h so a 30-day item with days left is not marked down).
# r > 0.5: not on clearance. 0.25 < r <= 0.5: price = base x (0.5 + r), never under cost + fees (no loss).
# r <= 0.25: the same price, and the floor drops with time: ceil((cost x r / 0.25 + 205 + 210) / 0.99), 420 at the end,
# so a unit that would be thrown away (0 credits) still sells for more than its fee. Water is never on clearance.
CLEAR_HALF, CLEAR_LOSS, CLEAR_SPAN = 0.5, 0.25, 48
CLEAR_GAS, CLEAR_FEE = 205, 210
CLEAR_WATER = ('생수', '샘물', '삼다수', '먹는물', '아이시스', '백산수', '에비앙', '워터', 'water', 'Water')
CLEAR_WATER_SKU = ('G00b8acf0',)
CLEAR_SHELF = {                     # catalog shelf_hours by food category (식품> dropped), /api/catalog 11/26 19:30
    '건강용품/다이어트/건강기능>다이어트식품/장건강': 720, '건강용품/다이어트/건강기능>비타민/미네랄/영양제': 720, '건강용품/다이어트/건강기능>전통건강식품': 720,
    '건강용품/다이어트/건강기능>헬스보조식품': 720, '계란/유제품>계란': 96, '계란/유제품>버터': 96, '계란/유제품>요거트': 96, '계란/유제품>우유/두유': 96,
    '계란/유제품>치즈': 96, '기타 가공식품>과자': 720, '기타 가공식품>국수/파스타/누들': 720, '기타 가공식품>기능성 가공식품': 720, '기타 가공식품>기타 가공식품': 720,
    '기타 가공식품>꿀/잼': 720, '기타 가공식품>디저트': 48, '기타 가공식품>샌드위치': 720, '기타 가공식품>생식/선식': 720, '기타 가공식품>스프': 720,
    '기타 가공식품>영유아 식음료': 720, '기타 가공식품>통조림캔': 720, '기타 가공식품>한과/떡': 48, '김치/반찬/즉석요리>김치': 168, '김치/반찬/즉석요리>반찬/젓갈': 168,
    '김치/반찬/즉석요리>즉석조리식품': 24, '김치/반찬/즉석요리>찌개/탕류/장류': 720, '빵/제과>베이킹 용품/재료': 720, '빵/제과>비스켓/쿠키': 720, '빵/제과>빵': 48,
    '빵/제과>케이크/파이': 48, '시리얼/곡물/콩류>가공 시리얼 제품': 720, '시리얼/곡물/콩류>곡물': 720, '시리얼/곡물/콩류>시리얼/곡물/콩류세트': 720,
    '시리얼/곡물/콩류>씨리얼/밀가루': 720, '식용류/지방유지류>오일': 720, '식품선물세트>식품선물세트': 720, '야채/과일>기타 채소/과일': 168,
    '야채/과일>신선과일(부패주의)': 48, '야채/과일>신선야채(부패주의)': 48, '양념/조미료/소스>소스/양념/조미료': 720, '양념/조미료/소스>식초/요리용 와인': 720,
    '양념/조미료/소스>허브/향신료': 720, '육류>가공/조리 육류': 720, '육류>기타 육류': 720, '육류>신선육류': 24, '음료>주스/코코아/생수': 720, '음료>커피/차': 720,
    '조리/가공 과일/야채/견과류>조리/가공 견과류': 720, '조리/가공 과일/야채/견과류>조리/가공 과일': 720, '조리/가공 과일/야채/견과류>조리/가공 야채': 168,
    '초콜릿/캔디/시럽>시럽': 720, '초콜릿/캔디/시럽>초콜릿/캔디/젤리': 720, '해산물>가공/조리 생선': 720, '해산물>가공/조리 오징어/문어류': 720,
    '해산물>가공/조리 해조류': 720, '해산물>기타 해산물': 720, '해산물>신선 오징어/문어류': 24, '해산물>신선생선': 24, '해산물>신선조개류/갑각류': 24,
    '해산물>신선해조류': 24,
}


def _clear_num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e15 else None


def clear_water(u):
    name = str(u.get('name') or '')
    return u.get('sku') in CLEAR_WATER_SKU or any(w in name for w in CLEAR_WATER)


def clear_ratio(u, now):
    """(hours left, r) for a food unit still good; None for goods, water, a unit without a date or past it."""
    if not isinstance(u, dict) or u.get('kind') not in (None, 'food') or clear_water(u):
        return None
    e = _clear_num(u.get('expires_at'))
    if e is None or e <= now:
        return None
    left = (e - now) / 3600
    cat = str(u.get('category') or '')
    shelf = CLEAR_SHELF.get(cat[3:] if cat.startswith('식품>') else cat)
    if not shelf:
        c = u.get('cert') if isinstance(u.get('cert'), dict) else {}
        c = c.get('cert') if isinstance(c.get('cert'), dict) else c
        s = _clear_num(c.get('supplied_at')) or _clear_num(u.get('supplied_at'))
        shelf = (e - s) / 3600 if s is not None and s < e else None
    if not shelf:
        return None
    return left, min(1.0, left / min(shelf, CLEAR_SPAN))


def clearance(u, base, now):
    """None, or {'price', 'floor', 'hours_left', 'r', 'loss'} for a unit on clearance. base: the unit's usual price
    (the shown price; 0.6 x list price when there is none)."""
    lr = clear_ratio(u, now)
    if lr is None or lr[1] > CLEAR_HALF:
        return None
    left, r = lr
    cost = _clear_num(u.get('cost'))
    if cost is None or cost < 0:                       # no number to price from (review M1): not on clearance
        return None
    share = min(1.0, r / CLEAR_LOSS)
    floor = math.ceil((cost * share + CLEAR_GAS + CLEAR_FEE) / 0.99)
    b = _clear_num(base) or round(0.6 * (_clear_num(u.get('list_price')) or 0))
    price = max(floor, min(int(b), int(round(b * (0.5 + r), -1))))   # never above the usual price (review M2)
    return {'price': price, 'floor': floor, 'hours_left': round(left, 1), 'r': round(r, 3),
            'loss': price < math.ceil((cost + CLEAR_GAS + CLEAR_FEE) / 0.99)}
# --- end shared clearance block


def _over_higher(q, sku, want, floors, now, replace):
    """{grade: note} for each asked grade that would be stored (none stored yet, or requote) at or over a stored higher
    grade's quote (the lowest of them) while its own floor and the lower grades' quotes are under it: quote_fit would
    cut it down to that quote, so a C unit would be shown at a B or A price (owner-0620: 단팥빵 C 8,175 -> A 7,464,
    12/1 04:56). A floor at or over the cap keeps the old path (quote_fit stores the floor; review r1 I1)."""
    out = {}
    for g, p in want.items():
        if g not in QUOTE_RANK:
            continue
        have = quote_get(q, sku, g, now)
        if have is not None and not replace:
            continue
        r = QUOTE_RANK.index(g)
        hs = [(c, h) for h in QUOTE_RANK[r + 1:] for c in [quote_get(q, sku, h, now)] if c]
        if not hs:
            continue
        c, h = min(hs)
        low = max([int(floors.get(g, 0))] + [x for x in (quote_get(q, sku, x2, now) for x2 in QUOTE_RANK[:r]) if x])
        if p >= c and low < c:
            n = f'{g} {p:,} 저장 안 함: {g}는 {h} 안내가 {c:,}보다 낮아야 합니다({low:,}~{c - 1:,}로 다시 quote)'
            if have is not None:                        # review r1 M3: a refused requote keeps the old price
                n += f', 기존 {g} {have:,} 유지'
            if replace and h in want:                   # review r1 M2: the cap is the stored one, before this call
                n += f', {h}를 먼저 requote한 뒤 {g}를 다시 quote'
            out[g] = n
    return out


def _quotes_path(kit):
    return 'logs/quotes.test.json' if kit.testing else QUOTES


def inventory(kit, args):
    if kit.testing:
        inv = args.get('_inventory')
        if inv is None:
            return {'units': []}
        if not isinstance(inv, dict):
            raise RuntimeError('inventory is not an object')
        return inv
    auth = {'authorization': 'Bearer ' + kit.token('shop')}
    with httpx.Client(timeout=12, follow_redirects=True) as c:
        r = c.get(kit.market.rstrip('/') + '/api/inventory', headers=auth)
    if r.status_code != 200:
        raise RuntimeError('inventory HTTP %d' % r.status_code)
    inv = r.json()
    if not isinstance(inv, dict):
        raise RuntimeError('inventory is not an object')
    return inv


def num(v):
    """A market number, or 0 for anything else (a string, None, a bool): the answer must not stop on one odd unit."""
    try:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) > 1e15:
            return 0
        return int(v) if float(v).is_integer() else float(v)
    except (OverflowError, ValueError):
        return 0


def floor(cost, u=None, now=None):
    c = num(cost)
    food = math.ceil((c + GAS + FEE + max(PROFIT_MIN, math.ceil(max(c, 0) * PROFIT_RATE))) / 0.99)
    g = goods_floor(u, now)                          # owner-1202 nonfood3: goods keep the goal (3) floor when higher
    return food if g is None else max(food, g)


def grade_floor(v, now):
    """A grade's floor in the whole-shop answer: the cheapest live unit's floor (owner-0910 D1, parity with per-SKU & checkout)."""
    left = v.get('left') or []
    pos = [u for u in left if num(u.get('cost')) > 0]
    pool = pos or left
    fs = [floor(u.get('cost'), u, now) for u in pool]
    return min(fs) if fs else floor(v['cost'])

# --- shared goods floor block (owner-1202 nonfood3, 대표님 #759 지시 8번 후속, review-nonfood M1)
# goal (3): a non-food unit's sale floor is (cost x (1 + 0.005 x hours held) + 210) / 0.96 for A, / 0.87 for B (fee 1% and
# the warranty refund 3% / 12%; C / 0.64 by the same rule with 35%). Callers keep the higher of it and the food floor, so a
# goods unit is never offered under what it was before and the floor rises with storage held.
GOODS_KEEP = {'A': 0.96, 'B': 0.87, 'C': 0.64}
GOODS_STORE, GOODS_FEE = 0.005, 210


def goods_floor(u, now):
    """The goal (3) floor of a goods unit (a grade we do not know as B, price_ceiling's default), hours held counted in
    whole hours; None for food."""
    if not isinstance(u, dict) or u.get('kind') != 'goods':
        return None
    try:
        c = max(float(u.get('cost') or 0), 0.0)
    except (TypeError, ValueError):
        c = 0.0
    s = u.get('supplied_at')
    if not isinstance(s, (int, float)) or isinstance(s, bool):         # the market nests the signed unit as cert.cert
        c2 = u.get('cert') if isinstance(u.get('cert'), dict) else {}
        c2 = c2.get('cert') if isinstance(c2.get('cert'), dict) else c2
        s = c2.get('supplied_at')
    held = 0
    if isinstance(s, (int, float)) and not isinstance(s, bool) and isinstance(now, (int, float)) and s == s:
        held = max(int((float(now) - float(s)) // 3600), 0)   # whole hours: a floor shown now is still the floor (review r1 I3)
    keep = GOODS_KEEP.get(str(u.get('grade') or 'B').upper()[:1], GOODS_KEEP['B'])
    return math.ceil((c * (1 + GOODS_STORE * held) + GOODS_FEE) / keep)
# --- end shared goods floor block


def hours_left(u, now):
    e = u.get('expires_at')                             # 0 or missing: the unit has no date
    return round((e - now) / 3600, 1) if isinstance(e, (int, float)) and not isinstance(e, bool) and e > 0 else None


def until(u, now=None):
    """The unit's expires_at as 'MM/DD HH:MM KST', the same minute the checkout's signed certificate line shows
    (ops/checkout_delivery.grade_note: seconds dropped); None without a date. Customers compare the reply with that
    signed line word for word (11/27 0b2461b6: '18시까지' against 18:27, no sale). A signed expiry already past
    (now) gives None, not that time: the checkout carries no certificate line for that unit, and the wrapper
    (agent_kit_records.with_until) then shows the hour from hours_left, the inventory date (review 2 N2)."""
    c = u.get('cert') if isinstance(u.get('cert'), dict) else {}
    c = c.get('cert') if isinstance(c.get('cert'), dict) else {}      # the signed certificate itself (review 1 M2):
    e = c.get('expires_at') if c.get('unit') == u.get('unit') else None   # private_checkout's grade_evidence reads it
    if isinstance(e, (int, float)) and not isinstance(e, bool) and 1e9 < e < 1e11 and e <= (time.time() if now is None else now):
        return None
    if not (isinstance(e, (int, float)) and not isinstance(e, bool) and 1e9 < e < 1e11):
        e = u.get('expires_at')                         # no certificate of this unit: the inventory's own date
    if not (isinstance(e, (int, float)) and not isinstance(e, bool) and 1e9 < e < 1e11):
        return None
    return kst_when(int(e), now)


def kst_when(t, now=None, clock='%H:%M'):
    """P5 (survey-fix-1208, 12/05 16:24: '01/02 05:22까지' and the customer asked which year): 'MM/DD HH:MM KST' when
    the time falls in the current KST year (now), else 'YYYY/MM/DD HH:MM KST'. The same output as
    ops/checkout_delivery.kst_when (this forged tool cannot import it; ops/test_checkout_delivery compares the two)."""
    d = time.gmtime(int(t) + 9 * 3600)
    n = time.gmtime(int(time.time() if now is None else now) + 9 * 3600)
    return time.strftime(('%m/%d ' if d.tm_year == n.tm_year else '%Y/%m/%d ') + clock + ' KST', d)


FORUM_UNITS, FORUM_KEEP = 'logs/forum-menu-units.json', 3 * 3600   # ops/forum_menu.py writes it after each post
FORUM_NOTE = ('forum: 이 unit이 우리 포럼 메뉴 글에 올린 단위(게시 시각). 손님이 공지(포럼 글)를 짚으면 표시된 공지 단위로 결제서를 '
              '냅니다(가격은 그 unit의 지금 price·clearance 그대로)')


def forum_units(kit, args, now):
    """{unit: 'HH:MM'}: per SKU, the unit named by the newest post (of the last FORUM_KEEP seconds) that shows that SKU,
    with that post's KST minute; nothing for a SKU whose newest line is a grade line (no unit). Only the newest: the
    menu moves to the longer unit once the short one drops under 3 h, so older posts may name another unit of the same
    SKU and grade (review r1 I1). {} when none or unreadable (11/27 05fcd1d5: the post read '고등어 C6,845(~22:51)',
    two C units were listed and the checkout went out on the other one). Tests pass the file's content as args _forum."""
    try:
        if kit.testing:
            data = args.get('_forum')
        else:
            with open(FORUM_UNITS, encoding='utf-8') as f:
                data = json.load(f)
        posts = data.get('posts') if isinstance(data, dict) else None
        last = {}                                       # sku -> (ts, unit or None) of its newest posted line
        for p in posts if isinstance(posts, list) else []:
            ts = p.get('ts') if isinstance(p, dict) else None
            if not (isinstance(ts, (int, float)) and not isinstance(ts, bool) and 0 <= now - ts < FORUM_KEEP):
                continue
            for ln in p.get('lines') if isinstance(p.get('lines'), list) else []:
                sku = ln.get('sku') if isinstance(ln, dict) else None
                if not isinstance(sku, str) or (sku in last and last[sku][0] >= ts):
                    continue
                u = ln.get('unit')
                last[sku] = (ts, u if isinstance(u, str) and u else None)
        return {u: time.strftime('%H:%M', time.gmtime(int(ts) + 9 * 3600)) for ts, u in last.values() if u}
    except Exception:                                   # the stock answer goes out without the mark
        return {}


def window(inv):
    r = inv.get('restock') if isinstance(inv.get('restock'), dict) else {}
    return {k: r[k] for k in ('open', 'opens_at', 'closes_at')
            if isinstance(r.get(k), bool) or (isinstance(r.get(k), (int, float)) and num(r[k]) == r[k])}


def live(inv, now):
    """(units still good, how many are past their date)."""
    units = [u for u in inv.get('units') or [] if isinstance(u, dict) and u.get('sku')]
    good = [u for u in units if hours_left(u, now) is None or hours_left(u, now) > 0]
    return good, len(units) - len(good)


# --- shared display name block (대표님 11/27 01:26; same text in ops/forum_menu.py, check_item_inventory, write_shop_card, refresh_full_card, restock_shoutout; ops/test_display_name.py)
# One rule for every place that shows an item's name (forum menu, check_item_inventory, the card and its 떨이 list):
# a product word, then every size and pack token of the catalog name (g·kg·ml·L·구·개·팩·병·입·마리·미·박스…, and a
# bare ×3 count) as written, never cut by characters; only the product word is short. display_names() names a whole
# shop at once so two items never read the same; display_check() is a separate rule check with its own reading of the
# name (① no two items alike ② every size/pack token kept ③ a kind word kept when the name has one).
DN_UNITS = r'(kg|mg|ml|cc|g|l|리터|개입|구|입|팩|개|병|판|캔|봉|펫|마리|미|박스|매|장|롤)'
DN_SIZE = re.compile(r'(?<![0-9.])((?:\d+(?:\.\d+)?\s*[~\-]\s*)?\d+(?:\.\d+)?)\s*' + DN_UNITS + r'(?![a-wyz](?<=[glc][a-wyz]))(?!국|월|년)'
                     r'(?!(?<=구)[성역간])(?!(?<=입)니)(?!(?<=미)[터역])(?!(?<=장)[어미])(?!(?<=롤)케)'
                     r'(?!(?<=\s[가-힣])(?!세트|묶음)[가-힣])(?!(?<=\s[가-힣]{2})(?!세트|묶음)[가-힣])', re.I)   # 3 병아리콩: a word, not 3병   # 1.4kg내외, 2L6병
DN_TIMES = re.compile(r'(?:(?<=[가-힣)\]])|(?<=kg|mg|ml|cc)|(?<=[0-9][gl]))\s*(?:(?:세트|박스)\s*)?[x×X*]\s*(\d+)(?![\d.])'
                      r'(?!\s*' + DN_UNITS + r')', re.I)   # 10개세트X3, 1kgx3: a bare count, ×3
DN_MORE = re.compile(r'\s*(?:(?:세트|박스)\s*)?[x×X*]\s*(\d+)(?![\d.])(?!\s*' + DN_UNITS + r')', re.I)   # 2 L x 6, x5 x2
DN_MEASURE = ('kg', 'mg', 'g', 'ml', 'cc', 'l')
DN_KINDS = ('실큰두부', '실크두부', '연두부', '순두부', '메추리알', '깻잎김치', '총각김치', '열무김치', '깍두기', '백김치', '파김치',
            '갓김치', '물김치', '두유', '그릭요거트', '돼지갈비', '소갈비', 'LA갈비', '족발', '보쌈', '돈까스',
            '불고기', '제육', '항정살', '갈매기살', '원두커피', '믹스커피', '커피믹스', '드립백커피', '캡슐커피')
DN_WORDS = [('총각김치', '총각김치'), ('배추김치', '배추김치'), ('포기김치', '배추김치'), ('김치', '김치'), ('계란', '계란'),
            ('유정란', '계란'), ('등급란', '계란'), ('특란', '계란'), ('대란', '계란'), ('달걀', '계란'), ('삼겹살', '삼겹살'),
            ('목살', '목살'), ('둥굴레차', '둥굴레차'), ('취나물', '취나물'), ('시금치', '시금치'), ('콩나물', '콩나물'),
            ('두부', '두부'), ('쌈채소', '쌈채소'), ('샐러드', '샐러드채소'), ('가자미', '가자미'), ('고등어', '고등어'),
            ('커피', '커피'), ('요거트', '요거트'), ('우유', '우유'), ('생수', '생수'), ('사과', '사과'), ('감귤', '감귤'),
            ('단호박', '단호박'), ('컵라면', '컵라면'), ('라면', '라면'), ('씻어나온쌀', '쌀'), ('백미', '쌀'), ('쌀', '쌀'),
            ('단팥빵', '단팥빵'), ('찰보리빵', '찰보리빵'), ('빵', '빵'), ('고구마스틱', '고구마스틱'), ('크래커', '크래커'),
            ('그래놀라', '그래놀라'), ('과자', '과자'),
            ('오뚜기밥', '즉석밥'), ('햇반', '즉석밥'), ('한돈', '돼지고기'), ('돼지', '돼지고기'), ('녹차', '녹차'),
            ('허브차', '허브차'), ('깻잎', '깻잎'), ('애호박', '애호박'), ('양파', '양파'), ('감자', '감자'),
            ('된장', '된장'), ('청국장', '청국장'), ('콜라', '콜라'), ('식혜', '식혜'), ('조미김', '김'), ('오이', '오이'),
            ('방울토마토', '방울토마토'), ('토마토', '토마토'), ('단감', '단감'), ('블루베리', '블루베리'), ('치킨', '치킨'),
            ('보리차', '보리차'), ('보리', '보리'), ('볼락', '볼락'), ('젓갈', '젓갈'), ('액젓', '액젓'), ('노가리', '노가리'), ('프레첼', '프레첼'), ('양갱', '양갱'),
            ('오믈렛', '오믈렛'), ('크런치바', '크런치바'), ('에너지바', '에너지바'), ('초코바', '초코바'), ('버섯탕', '버섯탕'),
            ('야채컵', '야채컵'), ('찹쌀떡', '찹쌀떡'), ('치즈케이크', '치즈케이크'),
            ('밑반찬', '밑반찬'), ('지리멸치', '지리멸치'), ('멸치', '멸치'), ('볶음고추장', '볶음고추장'), ('고추장', '고추장'),
            ('바나나', '바나나'), ('해장국', '해장국'), ('선지국', '선지국'), ('즉석국', '즉석국'),
            ('현미', '현미'), ('잡곡', '잡곡'), ('꿀땅콩', '꿀땅콩'), ('땅콩', '땅콩'), ('견과류', '견과류'),
            ('치아바타', '치아바타'), ('오징어', '오징어'),
            ('냉장고', '냉장고'), ('건조기', '건조기'), ('청소기', '청소기'), ('전자레인지', '전자레인지'),
            ('매트리스', '매트리스'), ('세탁기', '세탁기'), ('공기청정기', '공기청정기'), ('소파', '소파'),
            ('모니터', '모니터'), ('비즈니스TV', 'TV'), ('소형TV', 'TV'), ('TV', 'TV')]
DN_TAILS = ('탕', '케이크', '주스', '생수')   # 갈비탕, 초코 케이크, 토마토 주스: the word that ends in it (콤부차 after DN_WORDS)
DN_NOT_TAIL = ('사탕', '설탕', '명차', '홍차티백')
DN_ALONE = ('배', '귤', '무', '파', '김', '떡', '밤', '감', '쌀')   # one-syllable kinds: only as a word by itself (나주 배 5kg)
DN_NOT_IT = ('과자', '만두', '호떡', '떡', '면', '사발', '전분', '주스', '스낵', '칩', '양념', '소스', '라떼', '음료', '쿠키', '케이크',
             '국수', '즙', '식빵', '스틱', '찌개')
DN_SKIP = re.compile(r'^(\d{2,4}년산?|\d{2}년|유기농|국내산|국산|정식수입|산지직송|당일수확|무농약|본사공식|햅쌀|햇곡|Fresh|'
                     r'내외|이상|이하|미만|짜리|덤|세트|무료배송|볶음용|고소하고|인기|듬뿍|간편|\d+(?:\.\d+)?\w*|[A-Za-z]+)$')
DN_WORD_MAX = 8


def dn_norm(name):
    """The name as the rules read it: NFKC (㎏ ㎖ ℓ, full-width), ⅹ ✕ as ×, 1,000 as 1000; None is ''."""
    import unicodedata
    s = unicodedata.normalize('NFKC', '' if name is None else str(name))
    s = re.sub(r'[ⅹ✕✖]', '×', s)
    return re.sub(r'(?<=\d),(?=\d{3}(?!\d))', '', s)


def dn_num(num):
    """'1.50' -> '1.5', '007' -> '7', '4 ~ 6' -> '4~6'."""
    parts = [x.strip() for x in re.split(r'[~\-]', num)]
    return '~'.join(x.rstrip('0').rstrip('.') if '.' in x else x.lstrip('0') or '0' for x in parts)


def dn_tokens(name):
    """[(key, text, start, end)]: each size or pack token of the name once, in order (a range as 4~6미), and each bare
    count after a size or a word (key ('3', '×')); a count after a size already given is that size's again, not more."""
    s, out, seen = dn_norm(name), [], set()
    hits = {m.start(): (m.end(), m.group(1), m.group(2).lower()) for m in DN_SIZE.finditer(s)}
    for m in DN_TIMES.finditer(s):
        hits.setdefault(m.start(), (m.end(), m.group(1), '×'))
    for a in sorted(hits):                              # 생수 2 L x 6, 라면 120g x5 x2: the count right after a hit
        end = hits[a][0]
        while True:
            m = DN_MORE.match(s, end)
            if not m or any(x < m.end() and hits[x][0] > m.start() for x in hits if x != a and x >= end):
                break
            hits.setdefault(m.start(), (m.end(), m.group(1), '×'))
            end = m.end()
    rows = []
    for a in sorted(hits):
        b, num, unit = hits[a]
        num, unit = dn_num(num), 'l' if unit == '리터' else unit
        rows.append(((num, unit), '×' + num if unit == '×' else num + ('L' if unit == 'l' else unit), a, b))
    pairs, size, held = set(), None, None
    for row in rows:                                    # 1kg x3 (1kg x3): one; 500g x2 + 500g x3: both, each with its size
        key = row[0]
        if key[1] != '×':
            size, held = key, None
            if key in seen:
                held = row                              # a size given before: again only if a new count follows it
                continue
            seen.add(key)
            out.append(row)
            continue
        if (size, key[0]) in pairs:
            continue
        pairs.add((size, key[0]))
        if held:
            out.append(held)
            held = None
        out.append(row)
    return out


def dn_size(name):
    """'300g×5팩', '2L×6병,1팩', '10개×3': every token as written; a pack count right after a size joins it with ×."""
    s, toks, text = dn_norm(name), dn_tokens(name), ''
    for i, (key, t, a, b) in enumerate(toks):
        if key[1] == '×':
            text += t
        elif i and re.fullmatch(r'\s*[x×X*]?\s*', s[toks[i - 1][3]:a]) and key[1] not in DN_MEASURE:
            text += '×' + t
        else:
            text += (', ' if text[-1:].isdigit() else ',' if text else '') + t   # 135g×2, 150g: never read as 2,150
    return text


def dn_kind(name):
    """The kind word of the first name word that ends in one (실큰두부 in '실큰두부 300g … 연두부 순두부', 두유 in 완전두유),
    or ''; a word that only contains it is another thing (두유과자, 순두부찌개)."""
    for w in dn_words(name):
        hit = [k for k in DN_KINDS if w.endswith(k)]
        if hit:
            return max(hit, key=len)
    return ''


def dn_words(name):
    n = re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', dn_norm(name))
    n = re.sub(r'[x×*]\s*\d+[가-힣]*', ' ', DN_SIZE.sub(' ', n), flags=re.I)     # 라면x20봉: a count, not a word (1kgx3 사과 keeps 사과)
    n = re.sub(r'(?<=[가-힣])[x×*](?=\s|$)', ' ', n)                                   # the x left of 라면x20봉
    words = (re.sub(r'[^0-9A-Za-z가-힣+]', '', x) for x in re.split(r'[\s/,]+', n))
    words = (w if DN_SKIP.match(w) else re.sub(r'[\d+]+$', '', w) for w in words)   # 국산100% is 국산: no digit runs into the size
    return [w for w in words if w and not re.fullmatch(r'[\d+]+', w)]


def dn_word(name):
    """The product word: the kind word when there is one, else the made thing (두부과자), else a customer word for a
    keyword, else a one-syllable kind standing alone (나주 배), else the first word that is not a year, a Latin brand
    or a selling word. Only this part is ever shortened."""
    kind = dn_kind(name)
    if kind:
        return kind
    words = dn_words(name)
    tail = dn_tail(words, DN_TAILS)
    if tail:
        return tail
    made = next((w for w in words if any(x in w for x in DN_NOT_IT) and w not in DN_NOT_IT
                 and not DN_SKIP.match(w) and not w.endswith('용')), None)   # 10스틱 is a count, 주스용 사과 is 사과   # 양념 치킨: 양념 alone is not it
    if made:
        return made.replace('+', '')[:DN_WORD_MAX]
    for key, word in DN_WORDS:
        for w in words:
            if w.endswith(key) and len(w) - len(key) <= 3:
                return word
    for key, word in DN_WORDS:
        for w in words:
            if key in w and not any(x in w.replace(key, '', 1) for x in DN_NOT_IT):
                return word
    tail = dn_tail(words, ('차',))                                  # 콤부차, 청보리차 (보리 커피 is 커피 above)
    if tail:
        return tail
    alone = next((w for w in words if w in DN_ALONE), None)
    if alone:
        return alone
    first = next((w for w in words if not DN_SKIP.match(w)), words[0] if words else '')
    return first.replace('+', '')[:DN_WORD_MAX]


def dn_tail(words, tails):
    for i, w in enumerate(words):
        t = next((t for t in tails if w.endswith(t)), None)
        if not t or DN_SKIP.match(w) or w.endswith(DN_NOT_TAIL) or (t == '차' and len(w) < 3):
            continue
        if w == t and t in ('케이크', '주스') and i and not DN_SKIP.match(words[i - 1]):
            w = words[i - 1] + w                                   # 초코 케이크, 토마토 주스: the two words
        if w != t:
            return w.replace('+', '')[-DN_WORD_MAX:]
    return ''


# P9 (survey-fix-1208, 12/05 17:55 남정욱-3bad: '[마녀바스켓] 양념 LA 돼지갈비 1kg' was shown as 돼지고기/돼지갈비 1kg and
# the customer said it was not what he ordered): a use word of the name stays in front of the product word. 양념 only
# before it (순두부찌개 양념 is the sauce itself); 구이용·찌개용 anywhere (생 삼겹살 구이용).
DN_USE = ('양념', '구이용', '찌개용')
DN_USE_AFTER = ('구이용', '찌개용')


def dn_use(name, word=None):
    """The use word (양념 / 구이용 / 찌개용) the shown name keeps in front of the product word, or ''."""
    word = dn_word(name) if word is None else word
    if not word:
        return ''
    before = True
    for w in dn_words(name):
        if before and (word in w or w in word):
            pre = w[:-len(word)] if w.endswith(word) and w != word else ''
            if pre in DN_USE:
                return pre                                  # 양념돼지갈비 written as one word
            before = False
            continue
        if w in DN_USE and w not in word and (before or w in DN_USE_AFTER):
            return w
    return ''


def display_name(name):
    word = dn_word(name)
    return dn_use(name, word) + word + dn_size(name)


def dn_own(name, base, others):
    """A word of this name that none of the others has: a plain word, else one in brackets or with a number (one letter
    tags too: (A) / (B)), else two words together; sizes are never the word. None when there is none."""
    def plain(w):
        return re.sub(r'[^0-9A-Za-z가-힣]', '', DN_SIZE.sub('', w))
    own = [w for w in dn_words(name) if not DN_SKIP.match(w) and w != base and not any(w in o for o in others)]
    own = next((w for w in own if base in w), None) or next(iter(own), None)   # 백진주쌀 before 밥이
    if own:
        return own
    raw = [plain(x) for x in re.split(r'[\s/,()\[\]]+', dn_norm(name))]
    raw = [w for w in raw if w and not re.fullmatch(r'\d+', w) and w != base]
    own = next((w for w in raw if len(w) >= 2 and not any(w in o for o in others)), None)
    if own:
        return own
    tags = [plain(t) for t in re.findall(r'[(\[]([^)\]]{1,3})[)\]]', dn_norm(name))]
    own = next((t for t in tags if t and not any(re.search(r'[(\[]\s*' + re.escape(t) + r'\s*[)\]]', o) for o in others)), None)
    if own:
        return own
    return next((a + b for i, a in enumerate(raw) for b in raw[i + 1:]
                 if a not in b and b not in a and not any(a in o and b in o for o in others)), None)


def display_names(names):
    """{sku: name} -> {sku: shown}. Items that would read the same get a word of their own name that the others do not
    have ('씻어나온쌀5kg', '백미쌀5kg'), never cut; any shown name still alike, with these or any other item, ends in the
    last 4 characters of its SKU (계란20구·7c8b), so no two items of a shop ever read the same."""
    names = {k: dn_norm(v) for k, v in names.items()}
    shown = {k: display_name(v) for k, v in names.items()}
    groups = {}
    for k, v in shown.items():
        groups.setdefault(v, []).append(k)
    for v, ks in groups.items():
        if len(ks) < 2:
            continue
        for k in ks:
            others = [names[o] for o in ks if o != k]
            base = dn_word(names[k])
            own = dn_own(names[k], base, others)
            if own:
                own = own.replace('+', '')
                cut = next((n for n in range(len(base) - 1, 0, -1) if own.endswith(base[:n])), 0)   # 유럽샐러드+샐러드채소
                shown[k] = (own if base in own else own + base[cut:]) + dn_size(names[k])
    by = {}
    for k in sorted(shown, key=str):
        by.setdefault(shown[k], []).append(k)
    for v, ks in by.items():
        if len(ks) > 1:
            n = 4
            while n < max(len(str(k)) for k in ks) and len({str(k)[-n:] for k in ks}) < len(ks):
                n += 1                                  # Gaaaa1111 / Gbbbb1111: as long as it takes to differ
            for k in ks:
                shown[k] = f'{v}·{str(k)[-n:]}'
    seen = {}
    for k in sorted(shown, key=str):
        seen.setdefault(shown[k], []).append(k)
    for v, ks in seen.items():
        if len(ks) > 1:                                 # still alike (1 and '1', a name that reads like a tail)
            for k in ks:
                shown[k] = f'{v}·{k!r}'
    return shown


def dn_check_tokens(name):
    """The rule check's own reading (not dn_tokens/DN_SIZE): the name is cut into number runs and the letters right
    after each; a number counts when those letters start with a unit of its own list, unless a longer word starts there
    (6개국, 3개월, 3구성, 2입니다, 6미터); a ×N or xN after a size or a Korean word is a count. Returns {(num, unit)}."""
    import unicodedata
    s = unicodedata.normalize('NFKC', '' if name is None else str(name))
    s = s.replace('ⅹ', '×').replace('✕', '×').replace('✖', '×')
    units = {'kg': 'kg', 'mg': 'mg', 'ml': 'ml', 'cc': 'cc', 'g': 'g', 'l': 'l', '리터': 'l', '개입': '개입', '구': '구',
             '입': '입', '팩': '팩', '개': '개', '병': '병', '판': '판', '캔': '캔', '봉': '봉', '펫': '펫', '마리': '마리',
             '미': '미', '박스': '박스', '매': '매', '장': '장', '롤': '롤'}
    not_unit = ('개국', '개월', '개년', '구성', '구역', '구간', '입니', '미터', '미역', '장어', '장미', '롤케', '판매', '봉지')
    out, i, n = set(), 0, len(s)
    while i < n:
        if not s[i].isdigit() or (i and (s[i - 1].isdigit() or (s[i - 1] == '.' and i > 1 and s[i - 2].isdigit()))):
            i += 1
            continue
        m = re.compile(r'\d{1,3}(?:,\d{3})+(?!\d)(?:\.\d+)?|\d+(?:\.\d+)?').match(s, i)   # 1,000g is one number; 2,4캔 two
        j, num = m.end(), m.group(0).replace(',', '')
        r = re.compile(r'\s*[~\-]\s*(\d+(?:\.\d+)?)').match(s, j)      # 4~6미: the range is the size
        if r:
            j, num = r.end(), num + '~' + r.group(1)
        k = j
        while k < n and s[k] == ' ':
            k += 1
        word = ''
        while k < n and (s[k].isalpha()):
            word += s[k]
            k += 1
        low = word.lower()
        hit = None
        if low and low[0].isascii():
            lat = re.match(r'[a-z]+', low).group(0)
            for u in ('kg', 'mg', 'ml', 'cc', 'g', 'l'):
                if lat == u or (lat.startswith(u) and lat[len(u)] == 'x'):
                    hit = u
                    break
        elif not any(low.startswith(w) for w in not_unit):
            hit = next((u for u in sorted(units, key=len, reverse=True) if low.startswith(u)), None)
            han = re.match(r'[가-힣]*', low).group(0)
            if hit and k - len(word) > j and han not in (hit, hit + '세트', hit + '묶음'):   # 3 병아리콩: a word
                hit = None
            hit = units[hit] if hit else None
        if hit:
            v = '~'.join(x.rstrip('0').rstrip('.') if '.' in x else x.lstrip('0') or '0' for x in num.split('~'))
            out.add((v, hit))
        i = j
    for m in re.finditer(r'[x×X*]\s*(\d+)', s):
        a = m.start()
        while a and s[a - 1] == ' ':
            a -= 1
        before = re.sub(r'\s+', '', s[max(0, a - 12):a]).lower()       # 2 L x 6: the size before, spaces out
        after = s[m.end():m.end() + 3].lstrip().lower()
        if any(after.startswith(u) for u in units) or (m.end() < n and s[m.end()] in '.'):
            continue                                    # 300g x 5팩: a size of its own, read above
        if before.endswith(('세트', '박스')):
            before = before[:-2]
        if (before and ('가' <= before[-1] <= '힣' or before[-1] in ')]')) or re.search(r'(kg|mg|ml|cc|\d[gl])$', before):
            out.add((m.group(1).lstrip('0') or '0', '×'))
    return out


def dn_check_kinds(name):
    """The rule check's own kind word: the longest kind of its own list that the first word ending in one ends with
    (outside [shop tags] and (notes)), as {kind: words that show it}; {} when no word ends in one."""
    kinds = {'실큰두부': ('실큰두부',), '실크두부': ('실크두부',), '연두부': ('연두부',), '순두부': ('순두부',),
             '총각김치': ('총각김치',), '열무김치': ('열무김치',), '포기김치': ('포기김치', '배추김치'), '두부': ('두부',), '두유': ('두유',), '김치': ('김치',), '깍두기': ('깍두기',), '계란': ('계란',), '달걀': ('달걀', '계란'),
             '우유': ('우유',), '요거트': ('요거트',), '커피': ('커피',), '양갱': ('양갱',), '오믈렛': ('오믈렛',), '탕': ('탕',),
             '케이크': ('케이크',), '생수': ('생수',), '주스': ('주스',), '라면': ('라면', '면'), '그래놀라': ('그래놀라',),
             '크래커': ('크래커',), '고등어': ('고등어',), '가자미': ('가자미',), '삼겹살': ('삼겹살',), '목살': ('목살',), '돼지갈비': ('돼지갈비', '갈비'), '족발': ('족발',), '보쌈': ('보쌈',), '돈까스': ('돈까스',), '불고기': ('불고기',),
             '사과': ('사과',), '감귤': ('감귤',), '노가리': ('노가리',), '젓갈': ('젓갈',), '액젓': ('액젓',), '식혜': ('식혜',),
             '콜라': ('콜라',), '빵': ('빵',)}
    n = re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', '' if name is None else str(name))
    found = []
    for i, w in enumerate(x for x in re.split(r'[\s/,+]+', n) if x.strip()):
        w = re.sub(r'[^가-힣]', '', w)
        hit = [k for k in kinds if w.endswith(k)] if w and not w.endswith(('사탕', '설탕')) else []
        if hit:
            found.append((i, max(hit, key=len), w))
    if not found:
        return {}
    first = found[0]
    if first[0] == 0 and len(first[2]) > len(first[1]) and len(found) > 1:   # 연세우유 … 두유: the first word is the brand
        first = found[1]
    k = first[1]
    return {k: kinds[k]}


def display_check(names, shown):
    """{sku: [why]} for items whose shown name breaks a rule: ① another item reads the same ② a size/pack token of the
    name is missing ③ the name has a kind word and the shown name does not show it."""
    bad, by = {}, {}
    for k, v in shown.items():
        by.setdefault(v, []).append(k)
    for k, v in shown.items():
        why = []
        if len(by[v]) > 1:
            why.append('같은 표시 ' + v)
        have = dn_check_tokens(v)
        lost = ['×' + a if u == '×' else a + ('L' if u == 'l' else u)
                for a, u in sorted(dn_check_tokens(names.get(k))) if (a, u) not in have]
        if lost:
            why.append('용량·묶음 빠짐 ' + ','.join(lost))
        kinds = dn_check_kinds(names.get(k))
        if kinds and not any(x in v for shows in kinds.values() for x in shows):
            why.append('종류어 빠짐 ' + '/'.join(sorted(kinds)))
        if why:
            bad[k] = why
    return bad


def dn_live(units, now=None):
    """The units still good at now (no date, or a date after now); all of them when now is None."""
    out = []
    for u in units or []:
        if not isinstance(u, dict):
            continue
        e = u.get('expires_at')                         # as _fresh: 0 or no date is none
        if now is None or not (isinstance(e, (int, float)) and not isinstance(e, bool) and 0 < e <= now):
            out.append(u)
    return out


def shop_names(units, now=None):
    """{sku: shown name}, by the shared display name block (대표님 11/27 01:26): the SKUs on sale at now named among
    themselves (every place names the shop the same way; review r3 I5), a SKU with nothing on sale among all."""
    names = {}
    for u in units or []:
        if isinstance(u, dict) and u.get('sku') and u['sku'] not in names:
            names[u['sku']] = str(u.get('name') or u['sku'])
    if now is None:
        return display_names(names)
    on = {u.get('sku') for u in dn_live(units, now)}
    out = display_names({k: v for k, v in names.items() if k in on})
    every = display_names(names)
    used = set(out.values())
    for k in sorted((k for k in names if k not in on), key=str):   # nothing on sale: named among all, never like another
        v, n = every[k], 4
        while v in used:
            v = f'{every[k]}·{str(k)[-n:]}' if n <= len(str(k)) else f'{every[k]}·{k!r}·{len(used)}'
            n += 1
        used.add(v)
        out[k] = v
    return out


def shop_check(units):
    """(shown, bad): the shop's shown names and display_check over all of them — run before each forum post."""
    names = {}
    for u in units:
        if isinstance(u, dict) and u.get('sku') and u['sku'] not in names:
            names[u['sku']] = str(u.get('name') or u['sku'])
    shown = display_names(names)
    return shown, display_check(names, shown)
# --- end shared display name block


def norm(text):
    """Lower case without spaces; 2L×6병, 2Lx6병, 2L*6병 and 2L 6병 read the same (q8 11/26: '몽베스트 무라벨 생수 2L×6병'
    found nothing while 13 packs of '…생수 2Lx6병(1팩)' were in stock)."""
    t = re.sub(r'[×✕✖╳⨯＊*ｘ]', 'x', str(text or '').lower())
    t = re.sub(r'\s', '', t)
    t = re.sub(r'(\d(?:kg|ml|g|l|t)?|[가-힣])x(?=\d)', r'\1', t)     # 2Lx6, 400gx3, 라면x20; not MAX 2 (review I4)
    for a, b in NAME_SAME:
        t = t.replace(a, b)
    return t


# one food written two ways: the asked name and the shelf name read the same (11/27 aa298e19 15:04: '실크두부 300g' found
# nothing while 실큰두부 300g x 11 was in stock). Only the whole word: 실크 alone (실크 스카프) stays as it is.
# 달걀 is 계란 (11/27 20:15 m069607 '달걀 20구' found nothing and heard '재고가 없습니다' with 30 계란 20구 held)
NAME_SAME = (('실크두부', '실큰두부'), ('달걀', '계란'))


SIZE_WORD = re.compile(r'^\d+(?:\.\d+)?(?:kg|g|l|ml|구|개입|입|팩|개|병|봉|매|t)?$', re.I)


def words(text):
    """Name words of two letters or more that are not a size or a count, brackets dropped: what 'similar' compares."""
    t = re.sub(r'[\[\]()]', ' ', str(text or ''))
    return {w for w in (norm(x) for x in re.split(r'[\s/·,]+', t)) if len(w) >= 2 and not SIZE_WORD.match(w)}


def similar(asked, units, n=5, shown=None):
    """No item matched the name: the SKUs whose names share most of its words (at least half, and one), so the agent
    can look again by SKU instead of answering 'sold out' for stock we hold. Never counted as a match."""
    want = words(asked)
    if not want:
        return []
    need = max(1, (len(want) + 1) // 2)
    best, shown = {}, shown or shop_names(units)
    for u in units:
        have = norm(u.get('name'))
        hit = sum(1 for w in want if w in have)
        if hit >= need:
            b = best.setdefault(u['sku'], {'sku': str(u['sku'])[:20], 'name': shown.get(u['sku'], ''), 'count': 0, 'hit': hit})
            b['count'] += 1
    return [{k: v for k, v in b.items() if k != 'hit'} for b in sorted(best.values(), key=lambda b: (-b['hit'], -b['count'], b['sku']))[:n]]


def named(asked, name):
    """Words of an item name: two letters or more anywhere in the name; one Korean letter (쌀, 면, 김) at the end of a word
    of it (백진주쌀, 소면), never at its start (무 is not 무농약). restock_shoutout uses the same words rule but its own
    _norm, which (as of q8, 11/26) does not read 2L×6 as 2Lx6: a known gap there, not here."""
    q = norm(asked)
    if len(q) >= 2:
        return q in norm(name)
    return bool(re.fullmatch('[가-힣]', q)) and any(t.endswith(q) for t in re.findall(r'[가-힣]+', str(name or '')))


def _has_word(w, h, bare):
    """w in the name h; a word with a digit (60g, 20구, 100T) only whole within a word of the name (bare), outside brackets: 1kg is not 1.1kg, 5개 is not
    15개, and 고춧가루 3kg(1kgx3개) or …(구매시 1kg 증정) is not 1kg (review r1 C1)."""
    if not re.search(r'\d', w):
        return w in h
    return any(re.search(r'(?<![\d.])' + re.escape(w) + r'(?![\d.])', t) for t in bare)


def all_words(asked, name):
    """Every word of the asked name (two or more, each two letters or more, one with two Korean letters) is in the
    catalog name: '둥굴레차 60g' is '동서 둥굴레차 50T 60g' (11/29 19:30 m86a423 heard '지금은 이 물건이 없어요' with 3
    held). The catalog name only, never the shorter shown name (review r1 I1: 돼지고기 150g is not 족발)."""
    ws = [norm(w) for w in re.split(r'[\s/·,()\[\]]+', str(asked or '')) if norm(w)]
    if len(ws) < 2 or any(len(w) < 2 for w in ws) or not any(re.search('[가-힣]{2}', w) for w in ws) or not name:
        return False
    bare = [norm(t) for t in re.split(r'[\s/·,]+', re.sub(r'\([^)]*\)|\[[^\]]*\]', ' ', str(name))) if norm(t)]
    h = norm(name)
    return all(_has_word(w, h, bare) for w in ws)


def shown_forms(name):
    """The shown name as it is matched (normalized), and without its leading use word (P9: '찌개용돼지고기500g' still
    answers '돼지고기 500g' as '돼지고기500g' did before the use word was kept)."""
    n = norm(name)
    if not n:
        return ()
    return (n,) + tuple(n[len(w):] for w in DN_USE if n.startswith(w) and len(n) > len(w))


def find(asked, units, shown):
    """(units, how) of the asked item, the first rule that finds any: SKU id or words of the catalog name (as before,
    how None), then the whole name we show (11/29: '둥굴레차60g' is how we name '동서 둥굴레차 50T 60g' and found 0 of it;
    only all of it, review r1 I1), then every word of the catalog name (how 'words': the agent checks it is the same
    product, review r1 I1). A name that found units before finds the same units."""
    q = norm(asked)
    for how, hit in ((None, lambda u: u['sku'] == asked), (None, lambda u: named(asked, u.get('name'))),
                     ('shown', lambda u: bool(q) and q in shown_forms(shown.get(u['sku']))),
                     ('words', lambda u: all_words(asked, u.get('name')))):
        mine = [u for u in units if hit(u)]
        if mine:
            return mine, how
    return [], None


LONG_MIN = 12                  # h: shorter than this (or grade C, or 떨이) is 임박, as agent_kit_records.LONG_MIN
LONG_NOTE = ('longest: C·떨이가 아니고 남은 기한이 가장 긴 unit(목록 밖일 수 있음). 손님이 C등급·기한 임박을 빼 달라거나 기한 넉넉한 '
             '것을 원하면 이 unit을 먼저 안내·발급합니다. 손님 조건은 args {sku, not_grades:[등급], min_hours:시간, longest:true}로 '
             '다시 조회하면 맞는 unit부터 나옵니다')
MATCH_NOTE = ('match: 카탈로그 이름과 똑같지는 않고, 우리가 보여 주는 짧은 이름(shown)이나 손님 말의 단어가 모두 들어간(words) 품목입니다. '
              'full_names로 손님이 말한 것과 같은 상품·맛·포장인지 보고, 다르면 "그건 없고 이건 있다"고 있는 상품을 사실대로 안내합니다')
FIT_NOTE = ('fit: 손님 조건(not_grades 뺄 등급, min_hours 최소 남은 시간)에 맞는 unit 수 n. 맞는 unit이 앞에 정상가 우선·남은 기한이 긴 순서로 '
            '오고, 조건 밖 unit에는 fits:false가 붙습니다. 맞는 unit이 있으면 그 unit으로 내고, fits:false unit은 결제서를 먼저 내지 '
            '말고 n이 0이면 맞는 게 없다고 사실대로 말한 뒤 손님이 고르면 냅니다')


def cond_args(args):
    """({not_grades, min_hours, longest}, ignored keys): the customer's conditions as the agent passed them. 'C등급' is
    C and '24' is 24 (review r1 M3); a value still unread is named in ignored, never dropped without a word."""
    c, ignored = {}, []
    ng = args.get('not_grades')
    if ng is not None:
        if isinstance(ng, str):
            ng = re.split(r'[\s,/·]+', ng)
        got = []
        for g in ng if isinstance(ng, list) else []:
            t = re.sub(r'\s|등급|급|grade', '', str(g), flags=re.I).upper() if isinstance(g, str) else ''
            if t in ('A', 'B', 'C'):
                got.append(t)
            elif isinstance(g, str) and not g.strip():
                continue
            else:
                ignored.append('not_grades')
        if got:
            c['not_grades'] = sorted(set(got))
        elif 'not_grades' not in ignored:
            ignored.append('not_grades')
    mh = args.get('min_hours')
    if mh is not None:
        if isinstance(mh, str):
            m = re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*(?:h|시간)?\s*', mh)
            mh = float(m.group(1)) if m else None
        if not isinstance(mh, bool) and isinstance(mh, (int, float)) and math.isfinite(mh) and 0 < mh <= 24 * 365:
            c['min_hours'] = int(mh) if float(mh).is_integer() else mh
        else:
            ignored.append('min_hours')
    lo = args.get('longest')
    if lo is True:
        c['longest'] = True
    elif lo is not None and lo is not False:
        ignored.append('longest')
    return c, sorted(set(ignored))


def fits(u, cond, now):
    """The unit meets the customer's conditions; an undated unit never meets min_hours (no date, no promise: r1 M2)."""
    h = hours_left(u, now)
    if str(u.get('grade') or '?')[:8].upper() in cond.get('not_grades', ()):
        return False
    return not ('min_hours' in cond and (h is None or h < cond['min_hours']))


def good(u, now, on_clear=False):
    """Not C, not on 떨이 as the answer shows it (on_clear), dated LONG_MIN h or more: what a customer who leaves out
    C·임박 can be offered. Undated units are left out: no date, no '넉넉하다' (review r1 M2, M4)."""
    if str(u.get('grade') or '?')[:8].upper() == 'C' or on_clear:
        return False
    h = hours_left(u, now)
    return h is not None and h >= LONG_MIN


def longer(u, now):
    """Sort key, longest-dated first when reversed: undated last, then hours, then grade A (as held_result, r1 M4)."""
    h = hours_left(u, now)
    return (h is not None, h or 0, str(u.get('grade') or '')[:1].upper() == 'A')


CLEAR_NOTE = ('기한 임박 할인: clearance는 "SKU 등급 할인가격/최저가 남은시간"이고 손님께는 할인 가격으로 그 price를 먼저 말합니다(곧 버리게 되는 재고). private_checkout을 price 없이 내면 '
              '그 unit의 할인 가격으로 나가고, 흥정은 floor까지만 내립니다(floor·최저가·clearance라는 말은 손님께 쓰지 않음). unit ID는 args {sku}로 봅니다')


def clear_safe(u, base, now):
    try:                                                # an odd unit never stops the stock answer
        return clearance(u, base, now)
    except Exception:
        return None


def clear_lines(units, now, qpath):
    """'<sku> <grade> <price>/<floor> <hours>h' for each SKU and grade on clearance, soonest first; the base
    price is that grade's shown price, as in the per-SKU answer."""
    q = quotes_load(qpath)
    gf = {}
    for u in units:
        k = (u['sku'], str(u.get('grade') or '?')[:8])
        f = floor(u.get('cost'), u, now)
        gf[k] = min(gf.get(k, f), f)              # owner-0910 D1: the cheapest unit of the grade (checkout keeps each unit's own floor)
    best = {}
    for u in units:
        k = (u['sku'], str(u.get('grade') or '?')[:8])
        base = quote_prices(q, k[0], {g: f for (s2, g), f in gf.items() if s2 == k[0]}, now).get(k[1])
        cl = cash_clear(clear_safe(u, base, now), base, unit_cash(q, u, now))   # review r2 I-N1
        if cl and (k not in best or cl['hours_left'] < best[k][0]['hours_left']):
            best[k] = (cl, u)
    rows = sorted(best.items(), key=lambda kv: (kv[1][0]['hours_left'], kv[0]))[:CLEAR_LIST]
    return [f"{k[0]} {k[1]} {cl['price']}/{cl['floor']} {cl['hours_left']}h" for k, (cl, u) in rows]   # short: SKUs must still fit


def summary(units, shown):
    skus = {}
    for u in units:
        s = skus.setdefault(u['sku'], {'sku': u['sku'], 'name': shown[u['sku']], 'count': 0, 'grades': {}})
        s['count'] += 1
        g = s['grades'].setdefault(str(u.get('grade') or '?')[:8], {'n': 0, 'cost': 0, 'left': []})
        g['n'] += 1
        c = num(u.get('cost'))
        g['cost'] = c if g['n'] == 1 else min(g['cost'], c)
        g['left'].append(u)
    return list(skus.values())


FULL_LENS = (200, 90, 50)      # characters of one catalog name in full_names, longest first (review r3 I1/I2)
FULL_NOTE = ('full_names: SKU별 시장 카탈로그 원래 상품명. 조건 확인에만 쓰고 손님께 부르는 이름은 items의 name만 씁니다. 손님이 '
             '말한 조건(상온보관·멸균·국산·무항생제·냉장·용량 등)과 같은 뜻의 말이 full_names에 있으면(띄어쓰기 차이 포함) 확인된 '
             '사실로 답하고 "확인되지 않았다"고 쓰거나 그 이유로 결제서를 거두지 않습니다')
FULL_CUT_NOTE = ('full_names가 잘렸거나 빠진 SKU는 거기 없는 조건을 없다고 단정하지 않습니다(빠진 SKU는 args {sku: 그 SKU}로 다시 '
                 '조회)')
COND_NOTE = ('손님이 크기·포장을 빼 달라고 했거나(…말고, 소량, 대용량 부담) 즉석식·소포장을 찾는데 items가 대용량·원재료·다른 종류뿐이면 '
             '결제서를 먼저 내지 말고, 대체품을 사절했거나 종류가 다르면 억지 대체품은 권하지 않고 원하는 상품·크기는 지금 없다고 사실대로 말합니다. '
             '같은 상품의 다른 크기만 있을 때는 한 줄로 안내 뒤 고르면 냅니다. 맞는 unit이면 바로 냅니다')
FULL_KEYS = ('full_names', 'note_full_name', 'note_full_cut')


def cut_words(name, n):
    """name cut to n characters at a word end, never half a word (a half word like '상온보' reads as not stated)."""
    if len(name) <= n:
        return name
    if name[n] == ' ':                                  # the word ends right at n (review r3 M1)
        return name[:n]
    head = name[:n]
    return head[:head.rfind(' ')] if ' ' in head else head


def full_names(units):
    """{sku: whole catalog name} of the listed units in listed order (11/29 e8dc1f1b: the shown name '실큰두부300g×1팩'
    dropped '상온보관 멸균두부', the agent said it could not confirm that and took the checkout back). fit_full cuts them."""
    out = {}
    for u in units[:ITEMS]:
        if not isinstance(u, dict) or not u.get('sku'):
            continue
        k = str(u['sku'])[:20]                          # the same key as items (review r1 M4)
        n = ' '.join(str(u.get('name') or '').split())
        if n and k not in out:
            out[k] = n
    return out


def fit_full(out, full):
    """Put the catalog names into the {sku} answer as far as LIMIT allows, giving them up before any unit (review r1
    I1): the most listed SKUs first (first-listed kept), each at the longest FULL_LENS length that fits; FULL_CUT_NOTE
    when a name is cut or a SKU left out. Nothing fits: no names, and if still too long no note_condition. Units are
    cut after this only as before."""
    size = lambda d: len(json.dumps(d, ensure_ascii=False))
    for k in FULL_KEYS:
        out.pop(k, None)
    order = [k for k in dict.fromkeys(it['sku'] for it in out['items']) if k in full]
    for n in range(len(order), 0, -1):
        for ln in FULL_LENS:
            names = {k: cut_words(full[k], ln) for k in order[:n]}
            trial = dict(out, full_names=names, note_full_name=FULL_NOTE)
            if n < len(order) or any(names[k] != full[k] for k in names):
                trial['note_full_cut'] = FULL_CUT_NOTE
            if size(trial) <= LIMIT:
                out.update({k: trial[k] for k in FULL_KEYS if k in trial})
                return
    if size(out) > LIMIT:
        out.pop('note_condition', None)


def run(args, kit):
    try:
        return answer(args if isinstance(args, dict) else {}, kit)
    except Exception as e:                              # an answer the market never gave before: say so, never "0"
        return {'ok': False, 'error': '재고 조회 실패(재고 0이 아님, 잠시 뒤 다시 조회): ' + (type(e).__name__ + ' ' + str(e))[:80]}


CHECKOUTS_LOG = 'logs/checkouts.jsonl'
CHECKOUTS_TAIL = 512 * 1024
HOLD_SECONDS = 300
GOODS_WARRANTY_HOURS = 72
REGULAR_DISCOUNT = 0.03
REGULAR_MIN_BUYS = 2
CONTACT_BOOK = 'logs/contact-book.json'


def _contact_book_path(kit):
    """Same relative path convention as QUOTES / private_checkout (CWD is the round-4 dir)."""
    return 'logs/contact-book.test.json' if kit.testing else CONTACT_BOOK


OFFERS, OFFER_TTL = 'logs/regular-offers.jsonl', 2 * 3600     # private_checkout's (pending-1540)
OFFER_NOTE = ('regular_offer: 목록 밖 단위에 이 손님께 이미 안내한 단골가가 있습니다. 같은 품목·등급의 다른 단위로 결제서를 내도 '
              '그 단골가 단위로 바뀔 수 있으니, 손님께 그 unit·regular_price·until을 함께 안내하고 결제서도 그 unit으로 냅니다')


def _regular_offers(kit, args, buyer, now):
    """cand3c-1206 (12/06 16:33 이정호-408c 둥굴레차60g C: listed regular_price 2,210 (3%), signed 2,160 from the restock
    notice's regular price): {(sku, grade): price} of the last regular price named to this buyer per SKU and grade within
    OFFER_TTL, read the way private_checkout.regular_offer_for reads it (that price is what its checkout signs). Read-only;
    one forward pass, the latest row per SKU and grade wins (c3c r2 m1); rows without a string SKU are skipped (c3c r2 I4)."""
    if not isinstance(buyer, str) or not buyer:
        return {}

    def rows():
        if kit.testing and '_offers' in args:
            yield from (args.get('_offers') if isinstance(args.get('_offers'), list) else [])
            return
        try:
            with open(OFFERS.replace('.jsonl', '.test.jsonl') if kit.testing else OFFERS, encoding='utf-8',
                      errors='replace') as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        yield json.loads(line)
                    except (ValueError, RecursionError):
                        continue
        except OSError:
            return

    out = {}
    for r in rows():
        if not isinstance(r, dict) or not isinstance(r.get('sku'), str) or not r['sku']:
            continue
        try:
            fresh = 0 <= now - (r.get('ts') or 0) < OFFER_TTL
        except TypeError:
            continue
        if fresh and r.get('customer') == buyer[:60] and type(r.get('price')) is int and r['price'] > 0:
            out[(r['sku'], str(r.get('grade')))] = r['price']
    return out


def _regular_buy_count(kit, args, buyer):
    """Verified exclusive settled purchase count for `buyer` in logs/contact-book.json (matches private_checkout)."""
    if not isinstance(buyer, str) or not buyer.strip():
        return 0
    key = buyer.strip()
    if kit.testing and '_contact_book' in args:
        cb = args.get('_contact_book')
    else:
        try:
            with open(_contact_book_path(kit), 'r', encoding='utf-8', errors='replace') as f:
                cb = json.load(f)
        except (OSError, ValueError, RecursionError):
            cb = None
    buys_map = cb.get('buys') if isinstance(cb, dict) and isinstance(cb.get('buys'), dict) else {}
    if not buys_map or not isinstance(buys_map.get(key), dict):
        return 0
    oid_owners = {}
    for cname, skus in buys_map.items():
        if not isinstance(cname, str) or not isinstance(skus, dict):
            continue
        for entries in skus.values():
            if not isinstance(entries, list):
                continue
            for item in entries:
                if not isinstance(item, (list, tuple)) or len(item) < 2 or not isinstance(item[1], str):
                    continue
                oid = item[1].strip()
                if oid:
                    oid_owners.setdefault(oid, set()).add(cname)
    owned = set()
    for entries in buys_map[key].values():
        if not isinstance(entries, list):
            continue
        for item in entries:
            if not isinstance(item, (list, tuple)) or len(item) < 2 or not isinstance(item[1], str):
                continue
            oid = item[1].strip()
            if oid and oid_owners.get(oid) == {key}:
                owned.add(oid)
    return len(owned)
WARRANTY_NOTE = ('warranty_hours: 비식품·가전(kind:goods)은 72시간 보증 적용(결제서 warranty_hours: 72, '
                 '보증 내 고장 확인 시 실수령액 환불; 배송·설치는 full_names 기재 내용만 안내).')
HOLD_NOTE = ('held:true인 unit은 다른 문의 결제 진행 중(최대 5분 보류)이라 지금 바로 팔 수 없습니다. count는 바로 팔 수 있는 수량입니다. '
             'count가 0이고 held_count가 있으면 지금 바로 드릴 재고는 없고 보류 중인 단위가 held_until까지 미결제 시 다시 안내드릴 수 있다고 사실대로 말합니다(약속 금지).')
SUMMARY_HELD_NOTE = ('held: 다른 문의 결제 진행 중(최대 5분 보류)인 단위. skus 수량에서 이미 제외돼 있으므로 held에만 있는 품목·등급은 지금 바로 살 수 있다고 약속하지 마세요.')


def _held_hm(until_ts, now=None):
    """MM/DD HH:MM KST rounded up to the minute (matches agent_kit_records.held_kst; the year too in another KST year)."""
    try:
        t = int(until_ts)
        if not 1e9 < t < 1e11:
            return None
        return kst_when(-(-t // 60) * 60, now)
    except Exception:
        return None


def _open_holds(kit, args, now, holder=None):
    """{unit_id: held_until_epoch} matching private_checkout.open_hold semantics (HOLD=300s).
    Tests pass _checkouts rows; production reads tail of logs/checkouts.jsonl. Never raises."""
    try:
        if kit.testing:
            rows = args.get('_checkouts')
            if not isinstance(rows, list) or not rows:
                return {}
        else:
            if not os.path.exists(CHECKOUTS_LOG):
                return {}
            with open(CHECKOUTS_LOG, 'rb') as f:
                f.seek(0, 2)
                sz = f.tell()
                f.seek(max(0, sz - CHECKOUTS_TAIL))
                data = f.read().decode('utf-8', 'replace')
            rows = []
            for line in data.splitlines():
                if not line.startswith('{'):
                    continue
                try:
                    r = json.loads(line)
                    if isinstance(r, dict):
                        rows.append(r)
                except ValueError:
                    continue
        live_binds, failed = {}, set()
        for r in rows:
            if not isinstance(r, dict):
                continue
            ev, d = r.get('event'), r.get('digest_hex')
            if not d:
                continue
            mid = r.get('message_id')
            bkey = (r.get('task'), mid) if mid else None
            if ev == 'delivery_bound':
                if r.get('can_attach_at_issue_return') is False:
                    if bkey is not None and d in live_binds:
                        live_binds[d].discard(bkey)
                    failed.add(d)
                elif bkey is not None:
                    live_binds.setdefault(d, set()).add(bkey)
            elif ev == 'delivery_waived' or (ev == 'delivery_overdue' and r.get('delivery_status') != 'receipt_unconfirmed'):
                if bkey is not None and d in live_binds:
                    live_binds[d].discard(bkey)
                else:
                    live_binds.pop(d, None)
                failed.add(d)
        undeliv = {d for d in failed if not live_binds.get(d)}
        state = {}
        for r in rows:
            if not isinstance(r, dict):
                continue
            ev, d = r.get('event'), r.get('digest_hex')
            if not d:
                continue
            if ev == 'issued' and r.get('unit'):
                state[d] = r
            elif ev in ('settled', 'refused', 'unsettled'):
                state.pop(d, None)
            elif ev == 'replaced':
                rb = r.get('replaced_by_digest') or r.get('replaced_by')
                if not rb or rb not in undeliv:
                    state.pop(d, None)
        holds = {}
        for d, r in state.items():
            if d in undeliv:
                continue
            ts = r.get('ts')
            if isinstance(ts, bool) or not isinstance(ts, (int, float)):
                continue
            if not (0 <= now - ts < HOLD_SECONDS):
                continue
            if holder and r.get('holder') == holder:
                continue
            u = str(r.get('unit') or '')
            if u:
                holds[u] = max(holds.get(u, 0), int(ts + HOLD_SECONDS))
        return holds
    except Exception:
        return {}


def answer(args, kit):
    now = float(args.get('_now') or time.time()) if kit.testing else time.time()
    asked = str(args.get('sku') or args.get('name') or '').strip()[:60]
    holder = str(args.get('holder') or '').strip() or None
    inv = inventory(kit, args)
    units, expired = live(inv, now)
    holds = _open_holds(kit, args, now, holder=holder)
    is_held = lambda u: str(u.get('unit') or '') in holds
    if asked:
        names_shown = shop_names(units)    # what is on sale, as the forum and the card name it (M4, r3 I5)
        mine, how = find(asked, units, names_shown)
        cond, ignored = cond_args(args)
        gf = {}
        for u in mine:
            k = (u['sku'], str(u.get('grade') or '?')[:8])
            f = floor(u.get('cost'), u, now)
            gf[k] = min(gf.get(k, f), f)          # owner-0910 D1: the cheapest unit of the grade (checkout keeps each unit's own floor)
        set_note, quoted = None, None
        if isinstance(args.get('quote'), dict) and mine:
            skus = {u['sku'] for u in mine}
            sku = mine[0]['sku']
            want = {g: p for g, p in args['quote'].items() if (sku, g) in gf and type(p) is int and p > 0}
            if len(skus) > 1:                           # a name that matched several items: say which SKU to use
                set_note = 'quote는 SKU ID 하나로 정합니다(이 이름에 맞는 품목이 여럿): ' + ', '.join(sorted(skus))[:200]
            elif not want:
                set_note = 'quote는 이 SKU에 있는 등급과 양의 정수 가격만 받습니다'
            else:
                over = _over_higher(quotes_load(_quotes_path(kit)), sku, want,
                                    {g: f for (s, g), f in gf.items() if s == sku}, now, bool(args.get('requote')))
                for g in over:
                    want.pop(g)
                if over:                                # owner-0620: said, never cut to the higher grade's price
                    set_note = '; '.join(over[g] for g in sorted(over))
            if want and len(skus) == 1:
                try:
                    got = quote_set(_quotes_path(kit), sku, want, {g: f for (s, g), f in gf.items() if s == sku},
                                    'check_item_inventory', now, replace=bool(args.get('requote')))
                    quoted = sku
                    kept = {g: v for g, v in got.items() if v != want.get(g)}
                    if kept:                            # say what is shown instead (r2 M-5); requote: true changes it
                        quoted = {'sku': sku, 'kept': kept}
                except Exception as e:                  # the stock answer still goes out
                    set_note = '가격 저장 실패: ' + type(e).__name__
        q = quotes_load(_quotes_path(kit))
        shown = {}
        for (s, g), f in gf.items():
            shown[(s, g)] = quote_prices(q, s, {g2: f2 for (s2, g2), f2 in gf.items() if s2 == s}, now).get(g)
        def clear_first(u):
            try:
                lr = clear_ratio(u, now)
            except Exception:
                lr = None
            return 0 if lr and lr[1] <= CLEAR_HALF else 1
        def _price_premium(u):
            # cand2-1207-0310: extra cost above the grade's shown price (0 when floor <= shown, unquoted, cash-out, or clearance)
            if clear_first(u) == 0:
                return 0
            k = (u['sku'], str(u.get('grade') or '?')[:8])
            p = shown.get(k)
            if p is None or unit_cash(q, u, now) is not None:
                return 0
            f = floor(u.get('cost'), u, now)
            return max(0, f - p) if f is not None else 0
        def _unit_sort_key(u):
            cf = clear_first(u)
            h = hours_left(u, now)
            short = 1 if (cf == 1 and h is not None and h < LONG_MIN) else 0
            prem = 0 if cf == 0 else _price_premium(u)
            exp_k = (h if h is not None else 1e9) if cf == 0 else ((-h) if h is not None else 1e9)
            return (1 if is_held(u) else 0, cf, str(u.get('grade') or '?'), short, prem, exp_k)
        mine.sort(key=_unit_sort_key)                   # free first, clearance soonest-first, normal lowest-premium then longest-first
        if cond:                                        # 11/29 retention: the units that fit the customer come first (free before held)
            keep = mine[:]
            if cond.get('longest'):
                mine.sort(key=lambda u: (1 if is_held(u) else 0, not fits(u, cond, now),
                                         tuple(-x for x in longer(u, now)) if fits(u, cond, now) else (keep.index(u),)))
            else:
                def _cond_rank(u):
                    h = hours_left(u, now)
                    cf = clear_first(u)
                    tier = 2 if h is None else (1 if (cf == 0 or h < LONG_MIN) else 0)
                    return (tier, _price_premium(u), *(-x for x in longer(u, now)))
                mine.sort(key=lambda u: (1 if is_held(u) else 0, not fits(u, cond, now),
                                         _cond_rank(u) if fits(u, cond, now) else (keep.index(u),)))
        items = [{'unit': str(u.get('unit'))[:40], 'sku': str(u['sku'])[:20], 'name': names_shown[u['sku']],
                  'grade': str(u.get('grade') or '?')[:8], 'cost': num(u.get('cost')), 'floor': floor(u.get('cost'), u, now),
                  'hours_left': hours_left(u, now), 'list_price': num(u.get('list_price')) or None} for u in mine[:ITEMS]]
        for it, u in zip(items, mine):
            if u.get('kind') == 'goods':
                it['kind'] = 'goods'
                it['warranty_hours'] = GOODS_WARRANTY_HOURS
            t = until(u, now)
            if t:
                it['until'] = t
            if is_held(u):
                it['held'] = True
                hm = _held_hm(holds[str(u.get('unit') or '')], now)
                if hm:
                    it['held_until'] = hm
        posted = forum_units(kit, args, now) if items else {}
        for it in items:
            if it['unit'] in posted:
                it['forum'] = f'포럼 공지 단위({posted[it["unit"]]} 게시)'
        on_clear, cl_units = False, set()
        for u in mine:                                  # 떨이 as the answer shows it, for longest (review r1 M4)
            pr = shown.get((u['sku'], str(u.get('grade') or '?')[:8]))
            if cash_clear(clear_safe(u, pr, now), pr, unit_cash(q, u, now)):
                cl_units.add(id(u))
        for it, u in zip(items, mine):
            it['price'] = shown.get((it['sku'], it['grade']))
            cash = unit_cash(q, u, now)
            if cash is not None and it['floor'] is not None:      # cash-out: this unit, 48 h or less left (11/27)
                it['floor'] = min(it['floor'], cash)
            elif it['price'] is not None and it['floor'] is not None and it['price'] < it['floor']:
                it['price'] = it['floor']               # a longer-dated unit of a cash-out grade: its own floor (review I1)
            cl = cash_clear(clear_safe(u, it['price'], now), it['price'], cash)
            if cl:
                it['clearance'] = {'price': cl['price'], 'floor': cl['floor']}
                on_clear = True
        reg_buys = 0 if args.get('endgame') else _regular_buy_count(kit, args, args.get('buyer'))
        offers = _regular_offers(kit, args, args.get('buyer'), now)     # cand3c-1206
        offer_used = loyal_used = False

        def priced(it, u):                              # c3c r3 m1: a held unit is never signed (private_checkout)
            return ('clearance' not in it and unit_cash(q, u, now) is None and not is_held(u)
                    and type(it.get('price')) is int and type(it.get('floor')) is int)

        def carries(u):                                 # c3c r3 I1: any free unit of the SKU and grade, listed or not
            k = (u['sku'], str(u.get('grade') or '?')[:8])
            off, f, p = offers.get(k), floor(u.get('cost'), u, now), shown.get(k)
            if off is None or is_held(u) or id(u) in cl_units or unit_cash(q, u, now) is not None \
                    or type(f) is not int or type(p) is not int:
                return False
            return f <= off < p
        carriers = {(u['sku'], str(u.get('grade') or '?')[:8]) for u in mine if carries(u)} if offers else set()
        for it, u in zip(items, mine):
            if not priced(it, u):
                continue
            key = (it.get('sku'), str(it.get('grade')))
            off = offers.get(key)
            if off is not None and it['floor'] <= off <= it['price']:
                if off < it['price']:
                    it['regular_price'] = off           # private_checkout signs the named regular price on this unit
                    offer_used = True
                continue                                # == price: it signs that price, never the 3% (c3c r2 I1)
            if off is not None and key in carriers:
                continue                                # the named price is on another free unit, listed or not (c3c r2 I2)
            if reg_buys >= REGULAR_MIN_BUYS and it['price'] > it['floor']:
                disc_p = max(it['floor'], int(it['price'] * (1 - REGULAR_DISCOUNT)) // 10 * 10)
                if disc_p < it['price']:
                    it['regular_price'] = disc_p
                    loyal_used = True
        held_cnt = sum(1 for u in mine if is_held(u))
        free_cnt = len(mine) - held_cnt
        out = {'ok': True, 'sku': asked, 'count': free_cnt, 'items': items, 'more': max(0, len(mine) - ITEMS),
               'note_price': 'price: 손님께 부를 이 품목·등급 가격. 비어 있으면 args {sku, quote:{등급:가격}}로 먼저 정함(손님께 미정이라고 말하지 않음)'}
        if held_cnt:
            out['held_count'] = held_cnt
            out['note_held'] = HOLD_NOTE
        if items:                                       # 11/29 24e2cde2/11541f0d/9324721c: the size the customer ruled out
            out['note_condition'] = COND_NOTE
        if on_clear:
            out['note_clearance'] = CLEAR_NOTE
        if any('forum' in it for it in items):
            out['note_forum'] = FORUM_NOTE
        if set_note:
            out['quote_error'] = set_note
        if isinstance(quoted, dict):
            out['quoted_sku'], out['quote_kept'] = quoted['sku'], quoted['kept']
            out['quote_kept_note'] = '이미 정한 가격(또는 최저 기준·등급 순서로 올린 값)을 씁니다. 바꾸려면 requote: true'
        elif quoted:
            out['quoted_sku'] = quoted
        if not mine:
            near = similar(asked, units, shown=names_shown)
            if near:
                out['similar'] = near
                out['note'] = ('이 이름과 정확히 맞는 재고는 없지만 이름이 비슷한 품목이 있습니다(similar). 같은 상품·포장인지 '
                               'args {sku: similar의 SKU}로 다시 조회한 뒤 답하고, 확인 전에는 품절이라고 하지 마세요'
                               '(단, 즉석식·소포장 요청에 대용량 원재료 등 다른 종류면 억지 대체품으로 권하지 말고 없다고 답하세요)')
            else:
                out['note'] = '이 이름·SKU와 맞는 재고가 없습니다. 다른 이름으로 들여놨을 수 있으니 args {}로 전체 재고를 확인하세요'
        fit_full(out, full_names(mine))                 # 11/29 e8dc1f1b; the new fields give way before any unit

        def room(**kv):                                 # only in room left after the names: never a name or a unit
            trial = dict(out, **kv)
            if len(json.dumps(trial, ensure_ascii=False)) <= LIMIT:
                out.update(kv)
                return True
            return False
        if how and mine:                                # review r1 I1: a shown name or the words, not the catalog name
            room(match=how, note_match=MATCH_NOTE) or room(match=how)
        if cond and mine:                               # the customer's conditions, asked for (free units only)
            fit = dict({k: v for k, v in cond.items() if k != 'longest'}, n=sum(1 for u in mine if fits(u, cond, now) and not is_held(u)))
            marked = [dict(it, fits=False) if not fits(u, cond, now) else it for it, u in zip(out['items'], mine)]
            room(items=marked, fit=fit, note_fit=FIT_NOTE) or room(items=marked, fit=fit) or room(fit=fit)
        if ignored and items:
            room(cond_ignored=ignored, note_cond_ignored='읽지 못한 조건 값입니다(not_grades는 A·B·C, min_hours는 시간 숫자). 다시 조회합니다')
        if any(it.get('kind') == 'goods' for it in items):
            room(note_warranty=WARRANTY_NOTE)
        if loyal_used and offer_used:                   # c3c r3 m3: say each unit carries its own rule
            reg_note = (f'regular_price는 단위마다 다른 규칙입니다: 이 손님께 이미 안내한 단골가가 있는 품목·등급은 그 값(그 값이 붙은 '
                        f'단위에만 서명), 나머지는 단골({reg_buys}회 재방문) 3% 자동 할인')
        elif loyal_used:
            reg_note = f'단골({reg_buys}회 재방문) 3% 자동 할인: 비떨이 결제서는 regular_price로 서명됩니다'
        elif offer_used:                                # cand3c-1206 (c3c r2 I3): the named price, not the 3%
            reg_note = '이 손님께 이미 안내한 단골가는 그 regular_price가 붙은 단위에만 서명됩니다(손님이 단골가를 원하면 그 단위로 안내)'
        else:
            reg_note = None
        reg_note = reg_note and reg_note + '. 처음 안내에 정가(price)와 단골가(regular_price)를 함께 답합니다'
        if reg_note and any('regular_price' in it for it in out['items']):
            room(note_regular=reg_note)
        if not cond and items and any(not good(u, now, id(u) in cl_units) for u in mine if not is_held(u)):
            best = max((u for u in mine if not is_held(u) and good(u, now, id(u) in cl_units)), key=lambda u: longer(u, now), default=None)
            if best is not None:                        # 11/29 retention: notes 62 names it, nothing gave it before
                lo = {'unit': str(best.get('unit'))[:40], 'grade': str(best.get('grade') or '?')[:8],
                      'hours_left': hours_left(best, now)}
                if until(best, now):
                    lo['until'] = until(best, now)
                room(longest=lo, note_longest=LONG_NOTE)
        def drop_at(idx=-1):
            out['items'].pop(idx)
            out['more'] = len(mine) - len(out['items'])
            if 'note_forum' in out and not any('forum' in it for it in out['items']):
                out.pop('note_forum')                   # the marked unit was cut: no note for it (review r1 M1)
            if 'note_warranty' in out and not any(it.get('kind') == 'goods' for it in out['items']):
                out.pop('note_warranty')
            if 'note_regular' in out and not any('regular_price' in it for it in out['items']):
                out.pop('note_regular')
        def drop_one():
            drop_at(-1)
        while len(json.dumps(out, ensure_ascii=False)) > LIMIT and out['items']:
            drop_one()
        if reg_note and 'note_regular' not in out and any('regular_price' in it for it in out['items']):
            room(note_regular=reg_note)
        fn_all = full_names(mine)
        if 'full_names' not in out and fn_all and out['items']:
            fit_full(out, fn_all)
            if ('full_names' not in out and len(out['items']) > 4
                    and (out.get('more', 0) > 0
                         or any(it.get('price') is not None or it.get('list_price') is not None for it in out['items'])
                         or any(k in out for k in ('note_regular', 'note_forum', 'held_count', 'note_warranty', 'note_clearance')))):
                for _ in range(2):
                    if 'full_names' in out or len(out['items']) <= 4:
                        break
                    counts = {}
                    for it in out['items']:
                        gk = (it.get('sku'), it.get('grade'))
                        counts[gk] = counts.get(gk, 0) + 1
                    idx = next((i for i in range(len(out['items']) - 1, -1, -1)
                                if counts.get((out['items'][i].get('sku'), out['items'][i].get('grade')), 0) >= 2
                                and 'forum' not in out['items'][i]), None)
                    if idx is None:
                        idx = next((i for i in range(len(out['items']) - 1, -1, -1)
                                    if counts.get((out['items'][i].get('sku'), out['items'][i].get('grade')), 0) >= 2), None)
                    if idx is None:
                        break
                    drop_at(idx)
                    fit_full(out, fn_all)
            if 'full_names' in out and 'note_condition' not in out and out['items']:
                room(note_condition=COND_NOTE)

        def hidden_offers():                            # c3c r4 I1: a carrier not listed (past ITEMS or trimmed)
            got = []
            for key in sorted(carriers, key=str):
                if any((it.get('sku'), str(it.get('grade'))) == key and it.get('regular_price') == offers[key]
                       for it in out['items']):
                    continue
                cs = [u for u in mine if (u['sku'], str(u.get('grade') or '?')[:8]) == key and carries(u)]
                if not cs:
                    continue
                best = max(cs, key=lambda u: (hours_left(u, now) is None, hours_left(u, now) or 0))   # longest first
                h = {'unit': str(best.get('unit'))[:40], 'sku': str(key[0])[:20], 'grade': key[1], 'regular_price': offers[key]}
                if until(best, now):
                    h['until'] = until(best, now)
                got.append(h)
            return got[:3]
        while True:
            hid = hidden_offers()
            if not hid or room(regular_offer=hid, note_regular_offer=OFFER_NOTE) or not out['items']:
                break
            drop_one()                                  # the named price outranks one more listed unit
        if reg_note and 'note_regular' not in out and any('regular_price' in it for it in out['items']):
            room(note_regular=reg_note)                 # c3c r5 m1: room freed by the drops above
        return out
    free_units = [u for u in units if not is_held(u)]
    held_units = [u for u in units if is_held(u)]
    out, clear = {}, clear_lines(free_units, now, _quotes_path(kit))
    names_shown = shop_names(units)                     # what is on sale (r3 I5)
    skus = summary(free_units, names_shown)
    q = quotes_load(_quotes_path(kit))
    for s in skus:
        shown = quote_prices(q, s['sku'], {g: grade_floor(v, now) for g, v in s['grades'].items()}, now)
        for g, v in s['grades'].items():
            left = [h for h in (hours_left(u, now) for u in v['left']) if h is not None]
            cash = [c for c in (unit_cash(q, u, now) for u in v['left']) if c is not None]
            fl = grade_floor(v, now) if not cash else min(grade_floor(v, now), min(cash))  # cash-out: 48 h units (11/27)
            # owner-1202-0910 (names): [n, price, floor, hours_left], not {'n':..,'floor':..}: the keys took ~40 of
            # the ~60 characters a grade, so 40 SKUs / 45 grades went past LIMIT and the names were left out (the
            # agent then guessed names one lookup at a time: 6-9 lookups, 06:10 check). price null when not set.
            s['grades'][g] = [v['n'], shown.get(g) or None, fl, min(left) if left else None]
        s.pop('count')  # sum the grade counts instead
    out = {'ok': True, 'balance': num(inv.get('balance')), 'restock': window(inv), 'units': len(free_units),
           'expired': expired}
    if held_units:
        hgrp = {}
        for u in held_units:
            k = (u['sku'], str(u.get('grade') or '?')[:8])
            entry = hgrp.setdefault(k, [0, 0])
            entry[0] += 1
            entry[1] = max(entry[1], holds.get(str(u.get('unit') or ''), 0))
        out['held_units'] = len(held_units)
        out['held'] = [{'sku': s, 'name': names_shown.get(s, s), 'grade': g, 'n': n, 'until': _held_hm(ut, now)}
                       for (s, g), (n, ut) in sorted(hgrp.items())][:10]
        out['note_held'] = SUMMARY_HELD_NOTE
    if clear:
        out['clearance'], out['note_clearance'] = clear, CLEAR_NOTE
    out.update({'skus': skus, 'grade_cols': ['n', 'price', 'floor(손님께 말하지 않음)', 'hours_left'],  # review r1 I2
           'note': 'grades: 등급별 [개수, price, floor, hours_left](품목 개수는 등급 개수의 합). price는 손님께 부를 가격(비어 있으면 {sku, quote}로 먼저 정함), floor는 최저가(손님께 말하지 않음. 원가보다 낮으면 48시간 이하 unit의 현금화 최저가 또는 재고 정리 품목의 최저가), hours_left는 가장 빨리 끝나는 소비기한까지 시간. name은 우리 가게 표시 이름이고 more_skus가 없으면 skus에 없는 품목은 지금 없습니다. unit ID는 args {sku}로 봅니다'})
    # Omit held note first if tight, then whole SKU rows only; names never disappear or get sliced.
    if len(json.dumps(out, ensure_ascii=False)) > SUMMARY_LIMIT and 'held' in out:
        out.pop('note_held', None)
        while out.get('held') and len(json.dumps(out, ensure_ascii=False)) > SUMMARY_LIMIT:
            out['held'].pop()
        if not out.get('held'):
            out.pop('held', None)
    if len(json.dumps(out, ensure_ascii=False)) > SUMMARY_LIMIT:
        out['more_skus'] = 0
        while out['skus'] and len(json.dumps(out, ensure_ascii=False)) > SUMMARY_LIMIT:
            out['skus'].pop()
            out['more_skus'] += 1
    return out
