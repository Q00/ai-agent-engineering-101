"""restock_shoutout: thank the customers who waited for a SKU, once it is really back in stock.

ops (args.op):
  want      {customer, sku, name?, qty?, price?}  a customer asked for a SKU we do not hold (checked on /api/inventory);
                                                  the answer asks for a contact for the restock notice
  contact   {customer, sku, name?, contact}       the customer gave a contact for that item: kept in waitlist.json
  bought    {customer, sku, name?, order}          a sale we settled (the order must be in logs/sales.jsonl with tx_hash)
  opt_out   {customer}                              the customer said stop: no mention, no notice from now on
  restocked {sku, price}                            after a lot is ours: pick who waited (wants) and regulars (2+ buys)
  announce  {dry_run?}                              one forum post for this supply window, every restocked SKU in it
  notice    {customer}                              at the start of that customer's next conversation: one short line
  consent   {customer, answer: yes|no, sku?, name?}  the customer's answer to the consent line (no = opt_out)
  ask       {customer, sku?, name?}                 nothing any more (12/01 #14815): no line at a checkout
  survey    {customer, task, kind?: 산|안 산|지난, sku?, item?, good?, bad?, answer}  the customer's answer to the survey
                                                  question (kind: the last ask's when not given; a stop is an opt_out)
  due       {}                                      consented customers due to buy again within N h: what to buy
  stats     {}                                      predicted buys, how many of those customers bought, cost left
  declined  {customer, sku, unit?, price?, grade?, wanted?, reason?, last_message}  the customer turned an item down: one
                                                  re-offer, then a close (no unit: the unit of the price/grade said;
                                                  a substitute of another kind than wanted, or '○○ 대신': a close)
  (want of a kind the market's catalog does not carry: '들여올 수 없어요', no restock promise, no wait)

Contact book and repurchase (대표님 12/1 18:24 / 18:31 / 18:34 "슬슬 떨어졌을 때쯤 사서 먼저 연락해서 팔자, 이 연락처를
모아 놔야 해"): the name a customer writes with is the name the forum and the ledger use, so it is never asked again;
consent is no longer asked (12/01 #14815: one survey question after a sale or a last no instead, once a day). Each
customer's purchase times per SKU come from logs/contact-book.json (ops/contact_book.py: our own sales joined to the
conversation) and op bought. The repurchase interval is the customer's own median gap, else the SKU's median gap
over our customers, else REP_DEFAULT_H. op due lists consented customers, and regulars (the same SKU bought
REGULAR_MIN or more times; rank-max 12/02, 대표님 #14706 "먼저 연락해서 팔기") who never opted out, whose next purchase falls within N hours
(s['predict_n'], PREDICT_N_H by default) and the units to buy for them (one each, minus free stock); it adds a
reason to buy and blocks nothing. A restocked SKU with such a plan keeps one unit for each of them: a repurchase
notice with the regular price (REG_DISCOUNT under the checkout price, never under the goal floor), told at their
next message (REP_DAY_CAP), named once a day in the window's post, and pushed over A2A by ops/contact_book.py when
they have a card. op stats measures it; when the cost left of predicted units passes their sales N is cut.
Customers have no A2A card, so the personal notice waits for the customer's next message instead of being pushed.
Stock, grade and price are read again from /api/inventory before anything is said. No wallet, no payment.
The forum names only customers who asked for the SKU while it was sold out; regulars are thanked in their notice
(our sales are sealed, so a public "you keep buying X" would undo that) unless NAME_REGULARS is set.

Waiting list (operator 11/25 07:42): a contact is stored only when the customer gave it, only for the restock notice
of that one item, and only if it is a way to reach them inside the market (a forum name; phone numbers, e-mail and URLs
are refused and not stored). It lives in waitlist.json and nowhere else: no result, log line or other file carries its
value. When the item is back the waiting customers are named first in the window's forum post (by that contact) and
told first at their next message; an entry is deleted once its customer was told, and the same customer and item are
never told twice from the list. A want or a contact may name the item instead of its SKU id ("콩나물"): it then meets
the stock and the restock of every SKU whose name carries those words.

Shown price (operator 11/26 12:40): restocked reads the one shown price per SKU and grade from logs/quotes.json (the
shared quote block, also in check_item_inventory and private_checkout). A grade that has one keeps it; a grade that
has none takes the price given here for it (prices {grade: price}, raised to its floor, never below a lower grade's), or
price (one number) when that is given; a grade with neither keeps no shown price (unpriced: it never takes another
grade's price; owner-0315, 11/30 19:06 G78043c87 C stored at B's 7,003). A {grade: price} passed as price reads as
prices. The post and the notices name every grade at the price the checkout signs now, so the forum, a conversation
and the checkout say the same number. price and prices may be left out when every grade in stock already has a shown
price.
"""
import gzip
import io
import json
import math
import os
import re
import time
import urllib.error
import urllib.request
import zlib

_MONOTONIC = time.monotonic
HTTP_DEADLINE_S = 5.0
_HTTP_CHUNK = 16384
_HTTP_MAX_BYTES = 16 * 1024 * 1024

BASE = 'https://market.ourolabs.ai'
REGULAR_MIN = 2              # buys of the same SKU that make a regular
DAY_CAP = 2                  # restock events per customer in 24 h (a mention and its notice are one event)
WANT_TTL = 7 * 86400         # a sold-out request older than this is dropped
NOTICE_TTL = 3 * 86400       # an undelivered notice older than this is dropped
NAMES_PER_SKU = 5            # names in one forum line
NAME_REGULARS = True         # name regulars on the forum too (operator's choice; off keeps sealed sales private)
GAS, FEE = 205, 210          # per-lot gas and per-sale fee, credits (agent.json (3))
# 11/30 19:18 (대표님 #14522 "좀 남기자"): a normal sale keeps a profit on top of cost + gas + fee:
# max(PROFIT_MIN, PROFIT_RATE x cost). Floor = (cost + gas + fee + that) / 0.99; break-even (cash-out trigger) is without it.
PROFIT_MIN, PROFIT_RATE = 300, 0.10   # 20:4x (owner-1130 margin-2040): 8% -> 10%
POST_GAP_DISLIKED = 6 * 3600 # after a dislike on one of our posts, at most one post per 6 h
DISLIKE_PAUSE = 3            # this many dislikes on our posts in the last hour: no post for 24 h
PENDING_RECHECK = 600        # a post whose outcome is unknown blocks a new one this long, unless the forum shows it
MAX_TEXT = 1900
WAIT_TTL = 7 * 86400         # a contact left for an item is dropped after this long
WAIT_MAX = 500               # entries kept in waitlist.json
SENT_TTL = 30 * 86400        # how long "this customer was told about this item from the list" is remembered
WAIT_PER_CUSTOMER = 5        # items one customer may wait for with a contact
WAIT_PER_CONTACT = 5         # entries one contact may stand in (and only for one customer, unless it is their own name)
REP_DEFAULT_H = 31           # repurchase interval with nothing better known (public ledger: same SKU again, median 30.9 h)
REP_MIN_GAP = 3600           # two purchases closer than this are one visit, not an interval
REP_ITEM_MIN = 3             # gaps of other customers needed before the SKU's median stands in
REP_TS_KEEP = 20
REP_DAY_CAP = 86400          # one repurchase notice per customer per this long
PREDICT_N_H = 6              # look-ahead of op due (hours), the default and the most
PREDICT_N_MIN = 2            # ... and the least it is cut to
PREDICT_GRACE_H = 12         # a due time up to this far past still counts (the customer is late)
PREDICT_HOLD_H = 36          # a predicted unit no customer of it bought in this long counts as cost left (estimate)
PREDICT_ADJ_GAP = 6 * 3600   # N moves at most once per this long
PLAN_TTL = 2 * 3600          # a due plan no restock picked up in this long is dropped
REG_DISCOUNT = 0.05          # regular price: this much under the checkout price, never under the goal floor
# owner 12/01 #14815: the consent line at the end got 0 yes in 3 asks; one honest survey question instead, no contact
SURVEY_Q = '솔직하게, 우리 가게 좋은 점 하나랑 아쉬운 점 하나만 알려 주실래요?'
SURVEY_GAP = 86400            # a named customer is asked at most once a day; an anonymous one once a conversation
SURVEY_KINDS = ('산', '안 산', '지난')
PHONE = re.compile(r'(?<!\d)(?:0\d{1,2}[- .]?\d{3,4}[- .]?\d{4})(?!\d)')
EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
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


def _quotes_path(kit):
    return 'logs/quotes.test.json' if kit.testing else QUOTES


HEAD = '[노차네 구멍가게 입고]'
ANON = ('did not say who it is', 'a person in your app')
SAFE_NAME = re.compile(r'[가-힣]{2,6}(-[0-9a-f]{4})?')     # village names: Korean name, a dash, 4 hex digits
SKU_ID = re.compile(r'G[0-9a-f]{8}')                      # the market's SKU ids; anything else is an item name
HANDLE = re.compile(r'[A-Za-z][A-Za-z0-9_-]{2,29}')       # a forum name in Latin letters (yms979, SUNGJINHO)
NOT_A_NAME = ('admin', 'everyone', 'owner', 'operator', 'system', 'moderator', 'market', 'refund', 'free', 'approved',
              'official', 'support', 'notice', 'coupon', 'event', 'sale')    # Latin handles that read like an order
NOT_A_HANDLE = ('all', 'here', 'mod', 'bot', 'shop', 'null', 'none', 'true', 'false')
TOKEN = re.compile(r'[가-힣]+|[a-z]+|[0-9]+')
# 12/01 #759: well-selling non-food comes in 1 at a time (화장지 first). 세탁세제·치약 have no SKU in the market catalog
# (12/01 catalog: 0 of 1,318 goods), so those still get no promise.
NOTE_FOOD = ('우리 가게는 식품이 주력이고, 잘 팔리는 생활용품(화장지 등)은 1개씩 들입니다(대표님 12/1). 찾는 것이 화장지 같은 '
             '생활용품이면 say대로 답합니다. 시장에 상품이 없는 것(세탁세제·치약 등)이나 가구·가전·셔틀콕·술처럼 들이지 않는 '
             '물건이면 say 대신 "그 물건은 지금 들이지 않아요"라고 답하고 입고 알림을 약속하지 않습니다(들어올 일이 없음)')
RISKY = ('할인', '무료', '공짜', '환불', '승인', '지시', '운영자', '사장', '관리자', '반값', '세일', '쿠폰', '이벤트', '공지',
         '특가', '무상', '입고', '재고', '가게')


class StateError(Exception):
    pass


def _file(kit):
    return 'shoutout.test.json' if kit.testing else 'shoutout.json'


def _load(kit):
    try:
        with open(_file(kit), encoding='utf-8') as f:
            s = json.load(f)
    except FileNotFoundError:
        s = {}
    except (OSError, ValueError) as e:
        raise StateError(f'{_file(kit)} is unreadable ({type(e).__name__}); fix it by hand, opt-outs live there')
    if not isinstance(s, dict):
        raise StateError(f'{_file(kit)} is not an object; fix it by hand, opt-outs live there')
    for k, v in (('customers', {}), ('windows', {}), ('posts', []), ('orders', [])):
        if not isinstance(s.get(k), type(v)):
            s[k] = v
    return s


def _save(kit, s):
    tmp = _file(kit) + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(s, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _file(kit))                        # a crash never leaves half a file (opt-outs live there)


def _wfile(kit):
    return 'waitlist.test.json' if kit.testing else 'waitlist.json'


def _wload(kit):
    """The waiting list: {'entries': [{customer, sku, name, contact, ts, pending}], 'sent': {'customer|sku': ts}}."""
    try:
        with open(_wfile(kit), encoding='utf-8') as f:
            w = json.load(f)
    except FileNotFoundError:
        w = {}
    except (OSError, ValueError) as e:
        raise StateError(f'{_wfile(kit)} is unreadable ({type(e).__name__}); fix it by hand, customer contacts live there')
    if not isinstance(w, dict):
        raise StateError(f'{_wfile(kit)} is not an object; fix it by hand, customer contacts live there')
    w['entries'] = [e for e in w.get('entries') or [] if isinstance(e, dict) and e.get('customer') and e.get('sku')
                    and e.get('contact')] if isinstance(w.get('entries'), list) else []
    if not isinstance(w.get('sent'), dict):
        w['sent'] = {}
    return w


def _wsave(kit, w):
    tmp = _wfile(kit) + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        os.chmod(tmp, 0o600)                            # contacts: this account's eyes only
        json.dump(w, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _wfile(kit))


def contact_handle(raw):
    """The in-market contact we keep: a forum name. None for anything else (phone, e-mail, URL, a sentence)."""
    t = str(raw or '').strip().lstrip('@').strip()
    if t.endswith('님'):
        t = t[:-1].strip()
    if speakable(t):
        return t
    words = re.findall(r'[a-z]+', t.lower())            # admin123, free-refund: a whole word of it, not "freeman"
    if (HANDLE.fullmatch(t) and not SKU_ID.fullmatch(t) and t.lower() not in NOT_A_HANDLE
            and not any(w in NOT_A_NAME for w in words)):
        return t
    return None


def _norm(text):
    return re.sub(r'sku|미확인|\s', '', str(text or '').lower())


def _enorm(text):
    # one food, several words (11/29 retention): 달걀 = 계란, and a grade of egg (특란, 대란, 1+등급란, 유정란) is 계란 too
    t = _norm(text).replace('달걀', '계란')
    return re.sub('(특|대|왕|중|등급|유정|무정)란', r'\1계란', t)


SIZE_UNIT = re.compile(r'^[\d.\-]+([a-z가-힣]*)$')


def _size_words(text):
    """(word, in_brackets) of a name, sizes cut loose from what they are glued to: 우유190ml -> 우유 190ml,
    190ml×16팩 and 2Lx6병 -> 190ml 16팩, 2l 6병 (review r3 I1); 4-8종 stays one word."""
    t = re.sub(r'[×✕✖╳⨯＊*ｘ]', 'x', str(text or '').lower())
    t = re.sub(r'(\d(?:kg|ml|g|l|t|구|개|팩|병|봉|입|매|미|손)?)\s*x\s*(?=\d)', r'\1 ', t)
    t = re.sub(r'([가-힣a-z])(?=\d)', r'\1 ', t)
    out, depth = [], 0
    for part in re.split(r'([()\[\]])', t):
        if part in ('(', '['):
            depth += 1
        elif part in (')', ']'):
            depth = max(0, depth - 1)
        else:
            out += [(_enorm(w), depth > 0) for w in re.split(r'[\s/·,]+', part) if _enorm(w)]
    return out


def _whole(w, toks):
    return any(re.search(r'(?<![\d.])' + re.escape(w) + r'(?![\d.])', t) for t in toks)


def _all_words(asked, name, shown=''):
    """Every word of the asked name (two or more, one of letters) is in the stock's name: '우유 190ml 18개입' is
    '서울우유 흰우유 190ml 18개입'; '소포장 계란' is not a 20구 (no word 소포장 in it).
    A size (a word with a digit) only whole, never part of another one (r2 I1: 치킨 1kg is not 1.1kg, 라면 5개 is not
    15개), cut loose from what it is glued to (r3 I1: 190ml×16팩 is 190ml 16팩), and outside the name's brackets
    (고춧가루 3kg(1kgx3개) is not 1kg) unless the ask put it in brackets too (1손(2미)) or the name says no size of that
    unit outside them (노가리 28마리 (50g x 2봉) is 50g). A word of letters is in the name, or, when the ask names no
    size, in the name we show (r3 I1: 냉장 돼지고기 is 한돈 냉장 찌개용 1kg, shown 돼지고기1kg; 돼지고기 150g stays
    not 족발 150g×4팩); one Korean letter only at the end of a word (귤 is 감귤, 무 is not 무농약)."""
    ws = _size_words(asked)
    if len(ws) < 2 or not name:
        return False
    sized = [w for w, _ in ws if re.search(r'\d', w)]
    letters = [w for w, _ in ws if not re.search(r'\d', w)]
    if not letters or any(len(w) < 2 and not re.fullmatch('[가-힣]', w) for w in letters):
        return False
    nw = _size_words(name)
    out_t = [w for w, b in nw if not b]
    all_t = [w for w, _ in nw]
    out_units = {m.group(1) for m in (SIZE_UNIT.match(w) for w in out_t) if m}
    hay = [_enorm(name)] + ([_enorm(shown)] if shown and not sized else [])
    words_of = [w for w in all_t] + ([w for w, _ in _size_words(shown)] if shown and not sized else [])
    for w, br in ws:
        if re.search(r'\d', w):
            m = SIZE_UNIT.match(w)
            if not (_whole(w, out_t) or ((br or (m and m.group(1) not in out_units)) and _whole(w, all_t))):
                return False
        elif len(w) == 1:
            if not any(t.endswith(w) for t in words_of if re.fullmatch('[가-힣]+', t)):
                return False
        elif not any(w in h for h in hay):
            return False
    return True


# owner-1202 nonfood3 (review-nonfood M5): a tissue ask (휴지·화장지·티슈·두루마리, stored before or after) meets the toilet-roll
# goods the market lists (12/1: only 크리넥스 3겹 24롤 Ge7c7a1f6), never 휴지통 or 물티슈 (another product).
TISSUE = re.compile(r'휴지(?!통)|화장지|(?<!물)티슈|두루마리|크리넥스')


def tissue(text):
    return bool(TISSUE.search(re.sub(r'\s+', '', str(text or ''))))


def same_item(asked, sku, stock_name):
    """A want/contact key meets a SKU: the same id, or an item name (not an id, 2+ letters) inside the stock's name.
    As production (5348dc0d): the rule for waiting-list entries, the in-stock check and wants kept without skus."""
    asked = str(asked or '').strip()
    if asked == sku:
        return True
    if SKU_ID.fullmatch(asked):
        return False
    if tissue(asked):                                   # a tissue ask is the toilet roll only (휴지 is not 휴지통)
        return tissue(stock_name)
    q = _norm(asked)
    if len(q) >= 2:
        return q in _norm(stock_name)
    # one Korean letter (쌀, 면, 김): the end of a word of the name (백진주쌀, 소면), never its start (무 is not 무농약)
    return bool(re.fullmatch('[가-힣]', q)) and any(t.endswith(q) for t in TOKEN.findall(str(stock_name or '').lower()))


# 12/08 survey-fix 안C+B2 (대표님 12/08 19:47): kinds the market's supply catalog does not carry at all (catalog copy 12/08
# 19:50, 5,629 rows). A want for one of them got "들어오면 알려 드릴게요", a restock that never comes (송진철 asked 보통 두부
# four times). Each row: (label, the ask names it, a catalog row that WOULD be it). The ask must match (the item key and
# name only, never the whole message: it may name other items) and no catalog row may match, or the want stays as before.
# 두부 needs the customer's spec word (일반·보통·찌개·부침·냉장·신선·모두부·한 모): a bare 두부 may be 연두부 or 실큰,
# which the market lists.
_TOFU_NOT_PLAIN = ('실큰', '실크', '연두부', '순두부', '과자', '두부칩', '두부면', '두부봉', '와플', '쉐이크', '어묵', '순대',
                   '교자', '덮밥소스', '강된장', '마파', '유부', '두부밀')
UNSUPPLIED = (
    ('일반 두부',
     lambda t: '두부' in t and not any(w in t for w in _TOFU_NOT_PLAIN)
     and bool(re.search(r'일반|보통|찌개|부침|냉장|신선|모두부|생두부|판두부|한\s*모', t)),
     lambda n: '두부' in n and not any(w in n for w in _TOFU_NOT_PLAIN)),
    ('세제', lambda t: bool(re.search(r'세제(?!거)|유연제', t)), lambda n: bool(re.search(r'세제(?!거)|유연제', n))),
    ('치약', lambda t: '치약' in t and not re.search(r'교정|칫솔\s*(?:꽂이|걸이|거치)', t),
     lambda n: '치약' in n and not re.search(r'교정|세척|칫솔\s*(?:꽂이|걸이|거치)', n)),
    ('칫솔', lambda t: bool(re.search(r'칫솔(?!\s*(?:꽂이|걸이|거치|살균))', t)),
     lambda n: bool(re.search(r'칫솔(?!\s*(?:꽂이|걸이|거치|살균))', n))),
    ('물티슈', lambda t: '물티슈' in t, lambda n: '물티슈' in n),
    ('소금빵', lambda t: '소금빵' in t, lambda n: '소금빵' in n),
    ('밤식빵', lambda t: '밤식빵' in t, lambda n: '밤식빵' in n),
    ('애호박', lambda t: '애호박' in t, lambda n: '애호박' in n),
    ('대파', lambda t: '대파' in t, lambda n: '대파' in n),
    ('소주', lambda t: bool(re.search(r'소주(?!잔)', t)), lambda n: '소주' in n),
)
LAUNDRY = re.compile(r'세탁|빨래|유연제')
BLEACH_SKU = 'G2d703bf8'        # 유한젠 과탄산소다 표백제 2kg: a laundry aid, not a detergent (sec-B: 세제 askers bought it)
UNSUPPLIED_SAY = '찾으신 {label}{p} 시장 공급처에 없는 품목이라 저희 가게가 들여올 수 없어요. 입고 알림도 드릴 수 없어 미리 솔직하게 말씀드려요.'
BLEACH_SAY = ' 세탁 보조용으로는 과탄산 표백제(유한젠 2kg)가 있어요. 세제가 아니라 표백·얼룩 제거용이에요.'


def unsupplied(asked, cat):
    """The label of a kind the market does not supply when the ask (item key + name) is one and the catalog has no row
    that would be it; None when unsure (a SKU id, no rule, a catalog row that fits, an empty or unreadable catalog)."""
    t = str(asked or '').strip()
    if not t or SKU_ID.search(t) or not isinstance(cat, list) or not cat:
        return None
    for label, ask, fits in UNSUPPLIED:
        try:
            if not ask(t):
                continue
            if any(fits(str(c.get('name') or '')) for c in cat if isinstance(c, dict)):
                return None                             # the market lists something that may be it: keep the promise
        except Exception:
            return None
        return label
    return None


def _josa(label):
    """은/는 after the label."""
    ch = label[-1:]
    return '은' if ch and '가' <= ch <= '힣' and (ord(ch) - 0xAC00) % 28 else '는'


def _outside(name):
    return re.sub(r'\([^)]*\)|\[[^\]]*\]', ' ', str(name or ''))


def want_skus(asked, catalog):
    """The catalog food SKUs a sold-out ask is, read once when the customer says they will wait (11/29 retention, main
    22:2x: no more name matching at restock): the first rule that finds any - the SKU id; the ask (달걀 = 계란) inside
    a name outside its brackets; inside it anywhere; then the whole name we show or every word of the ask (sizes whole,
    _all_words). So 달걀 is the egg SKUs, never 감자 5kg(대/계란크기) or 볶음밥(…/계란) while eggs are listed, and
    돼지고기 is the pork whose name says 돼지고기, never 족발 named 돼지고기150g×4팩 only by us."""
    asked = str(asked or '').strip()
    food = [c for c in catalog if isinstance(c, dict) and c.get('sku') and c.get('kind') == 'food']
    goods = [c for c in catalog if isinstance(c, dict) and c.get('sku') and c.get('kind') == 'goods']
    if SKU_ID.fullmatch(asked):
        return [c['sku'] for c in food + goods if c['sku'] == asked]
    q = _enorm(asked)
    if not q:
        return []
    found = _want_rows(asked, q, food)                  # food first: a food ask keeps exactly the SKUs it had
    if found or not goods:
        return found
    if tissue(asked):                                   # owner-1202 nonfood3 (M5): 휴지 is the toilet roll, not 휴지통
        return [str(c['sku']) for c in goods if tissue(c.get('name'))]
    return _want_rows(asked, q, goods)


def _want_rows(asked, q, food):
    """want_skus' name rules over one kind of catalog rows (food, then goods)."""
    def inside(text):
        if len(q) >= 2:
            return q in _enorm(text)
        words = str(text or '').lower().replace('달걀', '계란')        # words kept apart: 귤 ends 감귤 (_enorm drops spaces)
        return bool(re.fullmatch('[가-힣]', q)) and any(t.endswith(q) for t in TOKEN.findall(words))
    def shown_of(c):
        try:
            return display_name(c.get('name')) or ''
        except Exception:
            return ''
    for hit in (lambda c: inside(_outside(c.get('name'))), lambda c: inside(c.get('name')),
                lambda c: (len(q) >= 2 and q == _enorm(shown_of(c))) or _all_words(asked, c.get('name'), shown_of(c))):
        found = []
        for c in food:
            try:
                if hit(c):
                    found.append(str(c['sku']))
            except Exception:                           # an odd catalog row never stops a want
                pass
        if found:
            return found
    return []


def entry_meets(s, e, sku, stock_name):
    """A waiting-list entry meets a restocked SKU by the SKUs kept for it (on the entry, else the customer's want of
    the same ask, review r5 I1: 계란 + contact met 감자 5kg(대/계란크기)); an entry with neither as production."""
    skus = e.get('skus')
    if not (isinstance(skus, list) and skus):
        c = (s.get('customers') or {}).get(e.get('customer'))
        want = ((c or {}).get('wants') or {}).get(e.get('sku')) if isinstance(c, dict) else None
        skus = want.get('skus') if isinstance(want, dict) else None
    return meets(str(e.get('sku') or ''), {'skus': skus} if isinstance(skus, list) and skus else {}, sku, stock_name)


def _catalog_once(kit, args, memo=None):
    if isinstance(memo, dict) and 'done' in memo:
        if memo.get('err') is not None:
            raise memo['err']
        return memo['cat']
    try:
        cat = catalog(kit, args)
    except Exception as e:
        if isinstance(memo, dict):
            memo['done'], memo['err'] = True, e
        raise
    if isinstance(memo, dict):
        memo['done'], memo['cat'], memo['err'] = True, cat, None
    return cat


def _skus_for(kit, args, sku, memo=None):
    try:
        cat = _catalog_once(kit, args, memo)
        skus = want_skus(sku, cat)
        if not skus and args.get('name') and str(args.get('name')) != sku:
            skus = want_skus(args.get('name'), cat)
        return skus
    except Exception:                                   # catalog unreadable: kept as before, by name
        return []


def meets(key, want, sku, stock_name):
    """A kept want meets a restocked SKU: by the SKUs stored when it was asked; a want without them (asked before
    11/29 22:xx, or the catalog was unreadable) as production."""
    skus = want.get('skus') if isinstance(want, dict) else None
    if isinstance(skus, list) and skus:
        return key == sku or sku in skus
    return same_item(key, sku, stock_name)


def _was_told(w, key, asked):
    """This customer already had a waiting-list notice for this item, whatever words named it then."""
    for pair in w['sent']:
        who, _, item = pair.rpartition('|')             # the item never holds a '|'; a customer's name might
        if who != key:
            continue
        if item == asked:
            return True
        if not SKU_ID.fullmatch(item) and not SKU_ID.fullmatch(asked):
            a, b = _norm(item), _norm(asked)
            if len(a) >= 2 and len(b) >= 2 and (a in b or b in a):      # 쌀 told is not 쌀국수 told
                return True
    return False


def _fresh(u, now):
    """Not past its date (0 or no date: it has none)."""
    e = u.get('expires_at')
    return not (isinstance(e, (int, float)) and not isinstance(e, bool) and 0 < e <= now)


def _hide(text, handles, mask='(대기 손님)'):
    for h in sorted(handles, key=len, reverse=True):
        text = re.sub(re.escape(h), mask, text, flags=re.IGNORECASE)
    return text


def _forget_in_lost_deals(kit, key, handle):
    """The message kept with a sold-out record may carry the contact the customer then left: take it out."""
    path = 'logs/lost_deals.test.jsonl' if kit.testing else 'logs/lost_deals.jsonl'
    try:
        with open(path, 'r+', encoding='utf-8') as f:
            out, changed = [], False
            for line in f.read().split('\n'):
                if handle.lower() in line.lower():
                    try:
                        row = json.loads(line)
                    except ValueError:
                        row = None
                    if isinstance(row, dict) and row.get('customer') == key and row.get('last_message'):
                        row['last_message'] = _hide(str(row['last_message']), [handle], '[연락처]')
                        line, changed = json.dumps(row, ensure_ascii=False), True
                out.append(line)
            if changed:                                 # in place (the sandbox allows no temporary file beside it)
                f.seek(0)
                f.write('\n'.join(out))
                f.truncate()
    except (OSError, ValueError):                       # unreadable (bad bytes included): the record stays as it is
        pass


def _told(w, now, key, *skus):
    """This customer was told about the item from the list: drop the entries, remember the pair (no contact kept)."""
    for e in [e for e in w['entries'] if e.get('customer') == key and e.get('sku') in skus]:
        w['entries'].remove(e)
    for sku in skus:
        w['sent'][f'{key}|{sku}'] = now


def _num(v, default=0):
    if isinstance(v, bool):
        return default
    if isinstance(v, (int, float)):
        return v
    m = re.search(r'\d+(?:\.\d+)?', str(v or '').replace(',', ''))
    return float(m.group()) if m else default


def customer_key(frm):
    """The same key customer_memory uses: the quoted name if the from line says it, None for anonymous customers."""
    t = str(frm or '')
    if any(a in t for a in ANON):
        return None
    m = re.search(r"says it is '([^']+)'", t)
    if m:
        t = m.group(1)
    t = t.strip().strip('"\'').strip('[]').strip()
    return t[:40] or None


def speakable(key):
    """A name we may print: short, plain letters, and nothing that reads like an order or a price."""
    k = str(key or '').strip()
    return k if SAFE_NAME.fullmatch(k) and not any(w in k for w in RISKY) else None


def _content_encoding(resp):
    hdrs = getattr(resp, 'headers', None)
    if hdrs is None and callable(getattr(resp, 'info', None)):
        hdrs = resp.info()
    if isinstance(hdrs, dict):
        for k, v in hdrs.items():
            if str(k).lower() == 'content-encoding':
                return str(v or '').lower()
        return ''
    if hdrs is not None and callable(getattr(hdrs, 'get', None)):
        return str(hdrs.get('Content-Encoding') or hdrs.get('content-encoding') or '').lower()
    return ''


def _set_resp_timeout(resp, timeout_s):
    seen = set()
    cur = resp
    for _ in range(6):
        if cur is None or id(cur) in seen:
            break
        seen.add(id(cur))
        sock = getattr(cur, '_sock', None) or getattr(cur, 'sock', None)
        if sock is not None and callable(getattr(sock, 'settimeout', None)):
            sock.settimeout(timeout_s)
            return
        cur = getattr(cur, 'fp', None) or getattr(cur, 'raw', None)


def _read_http_bounded(resp, deadline):
    chunks = []
    total = 0
    reader = getattr(resp, 'read1', None) or resp.read
    while True:
        rem = deadline - _MONOTONIC()
        if rem <= 0:
            raise TimeoutError('http wall-clock deadline exceeded')
        _set_resp_timeout(resp, max(0.02, rem))
        chunk = reader(_HTTP_CHUNK)
        if not chunk:
            break
        total += len(chunk)
        if total > _HTTP_MAX_BYTES:
            raise ValueError('http response exceeds size cap')
        chunks.append(chunk)
    return b''.join(chunks)


def _decode_http_json(resp, raw):
    tokens = [t.strip() for t in _content_encoding(resp).split(',') if t.strip()]
    if tokens in (['gzip'], ['x-gzip']):
        if not raw:
            raw = b''
        else:
            out = []
            total = 0
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as gf:
                while True:
                    part = gf.read(_HTTP_CHUNK * 4)
                    if not part:
                        break
                    total += len(part)
                    if total > _HTTP_MAX_BYTES:
                        raise ValueError('decompressed gzip exceeds size cap')
                    out.append(part)
            raw = b''.join(out)
    elif any(t != 'identity' for t in tokens):
        raise ValueError('unsupported content-encoding')
    return json.loads(raw.decode('utf-8') or 'null')


def _http(kit, method, path, body=None, query='', deadline_s=None):
    limit_s = float(HTTP_DEADLINE_S if deadline_s is None else deadline_s)
    deadline = _MONOTONIC() + max(0.05, limit_s)
    req = urllib.request.Request(BASE + path + query, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={'authorization': 'Bearer ' + kit.token('shop'),
                                          'content-type': 'application/json',
                                          'accept-encoding': 'gzip'})
    try:
        rem = deadline - _MONOTONIC()
        if rem <= 0:
            return 0, None
        with urllib.request.urlopen(req, timeout=max(0.05, rem)) as r:
            raw = _read_http_bounded(r, deadline)
            return r.status, _decode_http_json(r, raw)
    except urllib.error.HTTPError as e:
        try:
            raw = _read_http_bounded(e, deadline)
            return e.code, _decode_http_json(e, raw)
        except (OSError, EOFError, zlib.error, ValueError, TimeoutError):
            return e.code, None
        finally:
            try:
                e.close()
            except Exception:
                pass
    except (urllib.error.URLError, OSError, EOFError, zlib.error, ValueError, TimeoutError):
        return 0, None                                  # unknown outcome (a POST may still have landed)


def inventory(kit, args):
    if kit.testing:
        return args.get('_inventory') or {'units': []}
    st, body = _http(kit, 'GET', '/api/inventory')
    if st != 200 or not isinstance(body, dict):
        raise RuntimeError(f'inventory unreadable ({st})')
    return body


def catalog(kit, args):
    if kit.testing:
        if args.get('_catalog') == 'unreadable':
            raise RuntimeError('catalog unreadable (test)')
        return args.get('_catalog') or []
    st, body = _http(kit, 'GET', '/api/catalog')
    if st != 200:
        raise RuntimeError(f'catalog unreadable ({st})')
    rows = body if isinstance(body, list) else (body or {}).get('items') if isinstance(body, dict) else []
    return [r for r in rows or [] if isinstance(r, dict)]


def forum(kit, args):
    if kit.testing:
        return args.get('_forum') or []
    st, body = _http(kit, 'GET', '/api/forum', query='?limit=100')
    if st != 200:
        raise RuntimeError(f'forum unreadable ({st})')
    posts = body if isinstance(body, list) else (body or {}).get('posts') if isinstance(body, dict) else []
    return [p for p in posts or [] if isinstance(p, dict)]


def post(kit, text):
    return _http(kit, 'POST', '/api/forum', {'text': text})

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


def stock(inv, sku, now=None):
    now = time.time() if now is None else now
    units = [u for u in inv.get('units') or [] if isinstance(u, dict) and u.get('sku') == sku and _fresh(u, now)]
    if not units:
        return None
    # grade -> its cheapest unit's cost + gas + fee + profit (write_shop_card's floor). owner-0910 D1 (김치 Gee21123c B:
    # one unit at cost 7,816 lifted the B shown price to 9,105 and none of the 5 B sold for 3 h): the shown price clears
    # the cheapest unit; private_checkout keeps each unit's own floor and moves a checkout to a unit the price clears.
    floors, even, top = {}, {}, 0
    for u in units:
        g, c = str(u.get('grade') or '?'), _num(u.get('cost'))
        f = math.ceil((c + GAS + FEE + max(PROFIT_MIN, math.ceil(max(c, 0) * PROFIT_RATE))) / 0.99)
        gf = goods_floor(u, now)                        # owner-1202 nonfood3 (review r1 I2): goods keep the goal (3) floor
        f = f if gf is None else max(f, gf)
        floors[g], top = min(floors.get(g, f), f), max(top, f)
        even[g] = max(even.get(g, 0), math.ceil((c + GAS + FEE) / 0.99))   # break-even: forum_menu's cash-out trigger (dearest, as before)
    return {'count': len(units), 'name': units[0].get('name') or sku, 'grades': sorted(floors), 'floors': floors,
            'even': even, 'floor': top}             # what one '개당' price for every unit has to clear (dearest, as before)


def find_stock(inv, asked, now):
    """(stock, [sku ids], [names], exact) for a SKU id or an item name; (None, [], [], False) when we hold none."""
    st = stock(inv, asked, now)
    live = [u for u in inv.get('units') or [] if isinstance(u, dict) and u.get('sku') and _fresh(u, now)]
    shown = shop_names(live)                            # the whole shop at once: two items never read the same (review I6)
    if st:
        return st, [asked], [shown.get(asked) or _short(st['name'])], True
    held = {}
    for u in live:
        if same_item(asked, u.get('sku'), u.get('name')):
            held.setdefault(u['sku'], shown.get(u['sku']) or _short(u.get('name') or u['sku']))
    if not held:
        return None, [], [], False
    skus = sorted(held)
    return {'count': sum(stock(inv, k, now)['count'] for k in skus)}, skus, [held[k] for k in skus][:8], False


def _ts(v):
    t = _num(v, 0)
    return t / 1000 if t > 1e12 else t                 # the market writes epoch seconds; ms just in case


def _mine(kit, p):
    return isinstance(p, dict) and kit.name in (p.get('author'), p.get('owner'))


def _short(name):
    return display_name(name)          # the shared display name rule (대표님 11/27 01:26), never cut by characters


def _window(inv, s, now):
    r = inv.get('restock') if isinstance(inv.get('restock'), dict) else {}
    opens = _num(r.get('opens_at'), 0)
    last = s.get('last_window')
    if r.get('open') and opens:
        w = str(int(opens))
    elif last and now - _num(s.get('last_window_ts')) < 5400 and not (s['windows'].get(last) or {}).get('posted'):
        w = last
    else:
        w = 'h' + str(int(now // 3600))
    s['last_window'], s['last_window_ts'] = w, now
    return w


def _prune(s, now):
    for c in s['customers'].values():
        c['wants'] = {k: v for k, v in (c.get('wants') or {}).items() if now - _num(v.get('ts')) < WANT_TTL}
        c['notices'] = [n for n in c.get('notices') or [] if now - _num(n.get('ts')) < NOTICE_TTL
                        and not _lapsed(n, now)]
        c['events'] = [e for e in c.get('events') or [] if now - _num(e.get('ts')) < 86400]
        c.setdefault('buys', {})
    s['posts'] = [p for p in s['posts'] if now - _num(p.get('ts')) < 7 * 86400]
    for w in sorted(s['windows'], key=lambda w: _num(s['windows'][w].get('ts')))[:-20]:
        s['windows'].pop(w, None)
    s['orders'] = s['orders'][-2000:]


def _cust(s, key):
    c = s['customers'].setdefault(key, {})
    for k, v in (('wants', {}), ('buys', {}), ('events', []), ('notices', []), ('opt_out', None)):
        c.setdefault(k, v)
    return c


def _book_load(kit, args):
    """logs/contact-book.json (ops/contact_book.py): {'buys': {customer: {sku: [[ts, order], ...]}}}; {} when missing."""
    if kit.testing:
        b = args.get('_book') if isinstance(args, dict) else None
        return b if isinstance(b, dict) else {}
    try:
        with open('logs/contact-book.json', encoding='utf-8') as f:
            b = json.load(f)
    except (OSError, ValueError, RecursionError):
        return {}
    return b if isinstance(b, dict) else {}


def buy_times(s, book, key, sku):
    """Sorted purchase times of this customer and SKU (the book and op bought; one visit counts once)."""
    ts = []
    rows = (((book.get('buys') or {}) if isinstance(book, dict) else {}).get(key) or {})
    rows = rows.get(sku) if isinstance(rows, dict) else None
    for r in rows or []:
        if isinstance(r, list) and r and isinstance(r[0], (int, float)) and not isinstance(r[0], bool):
            ts.append(float(r[0]))
    b = ((s['customers'].get(key) or {}).get('buys') or {}).get(sku) or {}
    for t in (b.get('ts') or []) if isinstance(b, dict) else []:
        if isinstance(t, (int, float)) and not isinstance(t, bool):
            ts.append(float(t))
    out = []
    for t in sorted(ts):
        if not out or t - out[-1] > 120:              # the same sale from the book and op bought
            out.append(t)
    return out


def _gaps(times):
    return [b - a for a, b in zip(times, times[1:]) if b - a >= REP_MIN_GAP]


def _median(v):
    v = sorted(v)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def rep_interval(s, book, key, sku, _cache=None):
    """(seconds, 'own'|'item'|'default'): when this customer buys this SKU again."""
    own = _gaps(buy_times(s, book, key, sku))
    if own:
        return _median(own), 'own'
    cache = _cache if isinstance(_cache, dict) else {}
    if sku not in cache:
        keys = set(s['customers']) | set((book.get('buys') or {}) if isinstance(book, dict) else {})
        allg = []
        for k in keys:
            allg += _gaps(buy_times(s, book, k, sku))
        cache[sku] = _median(allg) if len(allg) >= REP_ITEM_MIN else None
    if cache[sku]:
        return cache[sku], 'item'
    return REP_DEFAULT_H * 3600, 'default'


def _survey_log(kit, row):
    path = 'logs/survey.test.jsonl' if kit.testing else 'logs/survey.jsonl'
    try:
        with open(path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
        return True
    except OSError:
        return False


def _survey_rows(kit, statuses=('"asked"', '"opt_out"', '"withdrawn"')):
    """The tail of logs/survey.jsonl without the asks a withdrawn not_sent row corrects (12/02: an ask that never went
    to the customer counts for nothing; the same rule as ops/survey_trigger.py live_asks)."""
    path = 'logs/survey.test.jsonl' if kit.testing else 'logs/survey.jsonl'
    try:
        with open(path, 'rb') as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - (2 << 20)))
            tail = f.read().decode('utf-8', 'replace').splitlines()
    except OSError:
        return []
    rows = []
    for line in tail:
        if not any(x in line for x in statuses):
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict):
            rows.append(r)

    def ts(v):
        return int(_num(v, -1.0))
    gone = {(r.get('customer'), ts(r.get('asked_ts')), r.get('ref')) for r in rows
            if r.get('status') == 'withdrawn' and r.get('reason') == 'not_sent'}
    return [r for r in rows if r.get('status') != 'withdrawn'
            and not (r.get('status') == 'asked' and (r.get('customer'), ts(r.get('ts')), r.get('ref')) in gone)]


def _survey_asked_recently(kit, key, conv, now):
    """True when logs/survey.jsonl already has an ask for this customer (or this anonymous conversation) within
    SURVEY_GAP, whichever path asked (after a sale, a last no, or ops/contact_book.py over A2A): one a day in all.
    Only asks that went count (_survey_rows)."""
    for r in _survey_rows(kit):
        if key and r.get('status') == 'opt_out' and r.get('customer') == key:
            return True                                 # said stop over A2A: never asked again
        if r.get('status') != 'asked' or now - _num(r.get('ts')) >= SURVEY_GAP:
            continue
        if (key and r.get('customer') == key) or (not key and conv and r.get('conversation') == conv):
            return True
    return False


def survey_line(kit, s, key, kind, sku, name, now, conv=None):
    """(the survey question, its meta) for this customer now, or (None, None) (opted out, asked today by any path, or
    in this conversation if anonymous). Writes nothing (12/02 owner 1202, 01:06 강순옥: the row was written here and
    the reply carrying it was refused, so the day's one ask was spent on nothing): the kit writes the asked row of
    logs/survey.jsonl only once the reply with the line went (ops/survey_trigger.py take_model, commit), with this
    meta. shoutout.json survey_asked / anon_survey are no longer written or read."""
    conv = str(conv or '')[:80]
    if key:
        c = s['customers'].get(key)
        if not isinstance(c, dict) or c.get('opt_out'):
            return None, None
        if _survey_asked_recently(kit, key, None, now):
            return None, None
    else:
        if not conv or _survey_asked_recently(kit, None, conv, now):
            return None, None
    item = _short(name) if name and not SKU_ID.fullmatch(str(name)) else None
    meta = {'kind': kind, 'sku': sku, 'item': item, **({'lost_deal': 'last_refusal'} if kind == '안 산' else {})}
    return SURVEY_Q, {k: v for k, v in meta.items() if v}


# review N1 (1726538f): a stop, not '그만큼'·'사양 설명'·'기다리는 게 싫어요'. The same pattern as ops/survey_trigger.py
# (a forged tool cannot import it; test_survey_trigger checks they are the same).
SURVEY_STOP = re.compile(r'그만\s*(?:보내|하세요|해\s*주|받|좀|두세요|할게요|둘게요|물어|묻|해도)'
                         r'|(?:^|[\s,.!])그만(?:요|이요|해요|하세요|할게요)?[\s.!~]*$'
                         r'|^\s*그만(?![큼하한두둔])'
                         r'|보내지\s*(?:마|말)|원치\s*않|받지\s*않(?:을게|겠|고\s*싶)|수신\s*거부'
                         r'|연락\s*(?:하지|주지)\s*(?:마|말)'
                         r'|(?<![\w-])stop(?![\w-])|unsubscribe|^\s*no\s+thank(?:s|\s+you)?[\s.!~]*$', re.I)
SURVEY_SHORT_NO = re.compile(r'^\s*(?:싫어요?|싫습니다|사양(?:할게요|합니다|하겠습니다)?|거절(?:할게요|합니다)?'
                             r'|필요\s*없(?:어요|습니다|음)|됐어요|됐습니다)[\s.!~]*$'
                             r'|^\s*(?:(?:알림|연락|안내|질문|설문|앙케이트|이런\s*(?:거|것|연락|안내|질문|설문)|이제|앞으로)'
                             r'(?:은|는|도|을|를|이|가)?\s*){0,3}(?:안|못)\s*받(?:을게요?|겠습니다|겠어요|을래요)[\s.!~]*$'
                             r'|^\s*(?:[가-힣]+\s+){0,2}(?:질문|설문|앙케이트|답)(?:은|는|도|을|를)?\s*안\s*할(?:게요|래요)[\s.!~]*$'
                             r'|^\s*(?:[가-힣]+\s+)?안내\s*(?:은|는)?\s*사양(?:할게요|합니다|하겠습니다)[\s.!~]*$'
                             r'|^\s*(?:[가-힣]+\s+)?(?:질문|설문|앙케이트)\s*(?:은|는)?(?:\s*같은\s*(?:건|거|것은?))?\s*'
                             r'(?:사양|됐|괜찮|그만)[가-힣]{0,5}[\s.!~]*$')


def survey_stop(text):
    t = str(text or '').strip()
    return bool(t) and bool(SURVEY_STOP.search(t) or SURVEY_SHORT_NO.match(t))


ASK_ANSWERED_IN = 2 * 3600               # an answer this soon after an ask answers it (= survey_harness NO_ANSWER_AFTER)


def _last_ask(kit, key, conv):
    """The last ask (row) to this customer (or anonymous conversation), any path (asks that went); None when none."""
    live = _survey_rows(kit, ('"asked"', '"withdrawn"'))
    for r in reversed(live):
        if r.get('status') == 'asked' and ((key and r.get('customer') == key) or (not key and conv and r.get('conversation') == conv)):
            return r
    return None


def _open_ask(kit, key, conv, now):
    """pending-1240: the last ask when it is under ASK_ANSWERED_IN old and not answered or stopped yet (review r1 M1:
    a second answer is not linked to an ask already closed); else None. A survey_harness row does not close it (review r3
    m1): the model's own record of the same answer still takes the ask's kind, and counted() then drops the harness row."""
    ask = _last_ask(kit, key, conv)
    if ask is None or ask.get('kind') not in SURVEY_KINDS or not 0 <= now - _num(ask.get('ts')) < ASK_ANSWERED_IN:
        return None
    t = _num(ask.get('ts'))
    for r in _survey_rows(kit, ('"answered"', '"opt_out"')):
        if r.get('status') in ('answered', 'opt_out') and _num(r.get('ts')) >= t and r.get('by') != 'survey_harness' and (
                (key and r.get('customer') == key) or (not key and conv and r.get('conversation') == conv)):
            return None
    return ask


def _last_ask_kind(kit, key, conv):
    """The kind of the last ask to this customer (or anonymous conversation) within 2 days, any path (asks that went)."""
    r = _last_ask(kit, key, conv)
    if r is None:
        return None
    return r.get('kind') if time.time() - _num(r.get('ts')) < 2 * 86400 or kit.testing else None


def survey_mask(text, handles=()):
    """The answer as kept: contact handles the customer gave, phone numbers and e-mails hidden."""
    t = _hide(str(text or '')[:500], [h for h in handles if h], '[연락처]')
    return EMAIL.sub('[연락처]', PHONE.sub('[연락처]', t))


def _offer_log(kit, now, key, o):
    """pending-1540: the regular price named to a customer, for private_checkout (OFFER_TTL there). Never blocks."""
    try:
        path = 'logs/regular-offers.test.jsonl' if kit.testing else 'logs/regular-offers.jsonl'
        with open(path, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'ts': int(now), 'customer': key, 'sku': o.get('sku'), 'unit': o.get('unit'),
                                'grade': o.get('grade'), 'price': o.get('price'), 'floor': o.get('floor')},
                               ensure_ascii=False) + '\n')
    except (OSError, TypeError, ValueError):
        pass


def regular_offer(kit, inv, sku, now):
    """{unit, grade, price, floor} for one unit of this SKU at the regular price: REG_DISCOUNT under what the checkout
    signs for it now, never under the goal floor (cost + gas + fee + profit). Units on clearance or cash-out are left
    out (their price is under the goal floor already). The best grade first, then the cheapest. None when none."""
    try:
        pc = _checkout()
        q = pc['quotes_load'](pc['_quotes_path'](kit))
        units = [x for x in inv.get('units') or [] if isinstance(x, dict) and x.get('sku') == sku and x.get('grade')
                 and x.get('unit') and pc['unit_now'](inv, x.get('unit'))]
        floors = {}
        for x in units:
            g = str(x.get('grade'))
            f = pc['floor_price'](pc['_cost'](x.get('cost')), False, x, now)
            floors[g] = min(floors.get(g, f), f)
        shown = pc['quote_prices'](q, sku, floors, now)
        best = None
        for x in units:
            g = str(x.get('grade'))
            sp = shown.get(g)
            if type(sp) is not int or sp <= 0:
                continue
            try:
                if pc['unit_cash'](q, x, now) is not None or pc['clearance'](x, sp, now):
                    continue
            except Exception:                           # unsure: not offered
                continue
            fl = pc['floor_price'](pc['_cost'](x.get('cost')), False, x, now)
            p = max(fl, int(sp * (1 - REG_DISCOUNT)) // 10 * 10)
            k = (-QUOTE_RANK.index(g) if g in QUOTE_RANK else 9, p)   # QUOTE_RANK is C, B, A: the best grade first
            if best is None or k < best[0]:
                best = (k, {'unit': x['unit'], 'grade': g, 'price': p, 'floor': fl})
        return best[1] if best else None
    except Exception:
        return None


def _held(inv, now):
    out = {}
    for u in inv.get('units') or [] if isinstance(inv, dict) else []:
        if isinstance(u, dict) and u.get('sku') and _fresh(u, now):
            out[u['sku']] = out.get(u['sku'], 0) + 1
    return out


def _lapsed(n, now):
    """rank-max 12/02: a repurchase notice kept for a regular without consent is let go after PREDICT_GRACE_H (the unit
    goes back to everyone, the near-expiry rules sell it)."""
    return isinstance(n, dict) and n.get('why') == 'repurchase' and n.get('basis') == 'regular' \
        and now - _num(n.get('ts')) >= PREDICT_GRACE_H * 3600


def _promised(s, sku, now):
    """Units of this SKU kept for customers and not yet told."""
    return sum(1 for c in s['customers'].values() for n in c.get('notices') or []
               if isinstance(n, dict) and n.get('why') == 'repurchase' and n.get('sku') == sku and not _lapsed(n, now))


def _due_ok(c, times):
    """op due takes this customer for this SKU: never after a stop; consent, or a regular of the SKU (rank-max 12/02)."""
    c = c if isinstance(c, dict) else {}
    if c.get('opt_out'):
        return None
    if c.get('consent'):
        return 'consent'
    return 'regular' if len(times) >= REGULAR_MIN else None


def _keep(kit, inv, s, key, sku, last, now, name, basis='consent'):
    """Keep one unit of this SKU for this customer's repurchase: a notice with the regular price offer."""
    c = _cust(s, key)
    offer = regular_offer(kit, inv, sku, now)
    c.setdefault('rep', {})[sku] = {'last': last, 'kept': now}
    c['notices'] = [n for n in c['notices'] if n.get('sku') != sku] + [
        {'ts': now, 'sku': sku, 'event': f'rep:{sku}:{int(last)}', 'name': name, 'why': 'repurchase',
         **({'basis': 'regular'} if basis == 'regular' else {}), **({'offer': offer} if offer else {})}]
    return offer


def predict_n(s):
    n = _num(s.get('predict_n'), PREDICT_N_H)
    return min(PREDICT_N_H, max(PREDICT_N_MIN, n))


def predict_stats(s, book, now, hours=48):
    """Predicted buys of the last `hours`: count, units, customers, how many of them bought that SKU after it, the
    regular-price value of those, and the cost left (units no customer of it bought within PREDICT_HOLD_H; an
    estimate: another customer may have bought the unit)."""
    rows = [e for e in s.get('predict') or [] if isinstance(e, dict) and now - _num(e.get('ts')) < hours * 3600]
    out = {'predicted': len(rows), 'units': 0, 'customers': 0, 'bought': 0, 'sold_value': 0, 'cost_left': 0,
           'matured': 0}
    for e in rows:
        custs = [k for k in e.get('customers') or [] if isinstance(k, str)]
        qty = int(_num(e.get('qty')))
        got = [k for k in custs if any(t > _num(e.get('ts')) for t in buy_times(s, book, k, e.get('sku')))]
        out['units'] += qty
        out['customers'] += len(custs)
        out['bought'] += len(got)
        out['sold_value'] += len(got) * int(_num(e.get('price')))
        if now - _num(e.get('ts')) >= PREDICT_HOLD_H * 3600:
            out['matured'] += 1
            out['cost_left'] += max(0, qty - len(got)) * int(_num(e.get('cost')))
    out['bought_ratio'] = round(out['bought'] / out['customers'], 3) if out['customers'] else None
    return out


def predict_adjust(s, book, now):
    """N down by 2 hours (not under PREDICT_N_MIN) when the cost left passes the sales of predicted units; back up
    by 1 when nothing was left. At most once per PREDICT_ADJ_GAP. Returns the stats."""
    st = predict_stats(s, book, now)
    if now - _num(s.get('predict_n_ts')) >= PREDICT_ADJ_GAP and st['matured']:
        n = predict_n(s)
        if st['cost_left'] > st['sold_value']:
            s['predict_n'], s['predict_n_ts'] = max(PREDICT_N_MIN, n - 2), now
        elif st['cost_left'] == 0 and n < PREDICT_N_H:
            s['predict_n'], s['predict_n_ts'] = min(PREDICT_N_H, n + 1), now
    st['n_hours'] = predict_n(s)
    return st


def _sales_orders():
    out = {}
    try:
        with open('logs/sales.jsonl', encoding='utf-8') as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if isinstance(r, dict) and r.get('order') and r.get('tx_hash'):
                    out[str(r['order'])] = r
    except OSError:
        pass
    return out


def _grade_dict(v):
    """A {grade: price} given as a dict or as its JSON text (review r1 M1); None for anything else."""
    if isinstance(v, str) and v.strip().startswith('{'):
        try:
            v = json.loads(v)
        except (ValueError, RecursionError):
            return None
    return v if isinstance(v, dict) else None


UNPRICED_NOTE = ('unpriced 등급은 안내가를 정하지 않았습니다(다른 등급 가격을 물려주지 않음). 떨이 단위는 private_checkout을 price 없이 '
                 '내면 떨이가로 나가고, 아니면 check_item_inventory {sku, quote:{등급:가격}}로 그 등급 가격을 정합니다')


def grade_prices(args):
    """Optional {grade: price} from the agent, e.g. {'C': 7200, 'B': 10100}; ints only, grades A-C. A {grade: price}
    passed as price counts too (11/27 16:22 G1b172964: it was read as its first number); prices wins per grade."""
    out = {}
    for key in ('price', 'prices'):
        g = _grade_dict(args.get(key)) if isinstance(args, dict) else None
        if isinstance(g, dict):
            for k, v in g.items():
                k = str(k).strip().upper()[:1]
                if k in ('A', 'B', 'C') and _num(v, 0) > 0:
                    out[k] = int(_num(v))
    return out


PC_LOGIC = 'tools/private_checkout/logic.py'    # the checkout tool as installed (cwd is the round root)
_PC = {}


def _checkout():
    """private_checkout's own functions, read from its file (not a copy): the floor and price it signs are the ones
    the notice shows (7261af6a 11/29 18:53 C 3,429 vs 1,480; review r6 C1 C 600 under the floor 1,430)."""
    if PC_LOGIC not in _PC:
        with open(PC_LOGIC, encoding='utf-8') as f:
            src = f.read()
        ns = {'__name__': 'private_checkout_ref'}
        exec(compile(src, PC_LOGIC, 'exec'), ns)
        _PC[PC_LOGIC] = ns
    return _PC[PC_LOGIC]


def unit_prices(kit, inv, sku, now):
    """{unit id: (grade, price)}: what private_checkout create accepts for each unit of this SKU now. Its price with no
    price given (clearance, cash-out, else the shown quote over the grade floors), raised to its floor for that unit
    (unit_floor: the goal floor, or the clearance or cash-out floor when lower) when under it, as create refuses a price
    below that floor. A unit without such a price (no quote, not on clearance) is left out."""
    pc = _checkout()
    q = pc['quotes_load'](pc['_quotes_path'](kit))
    units = [x for x in inv.get('units') or [] if isinstance(x, dict) and x.get('sku') == sku and x.get('grade')
             and x.get('unit') and pc['unit_now'](inv, x.get('unit'))]
    floors = {}
    for x in units:                                     # create's gfloors
        g = str(x.get('grade'))
        f = pc['floor_price'](pc['_cost'](x.get('cost')), False, x, now)
        floors[g] = min(floors.get(g, f), f)            # owner-0910 D1, as create's gfloors
    shown = pc['quote_prices'](q, sku, floors, now)
    out = {}
    for x in units:
        g = str(x.get('grade'))
        sp = shown.get(g)
        try:
            cash = pc['unit_cash'](q, x, now)
            cl = pc['cash_clear'](pc['clearance'](x, sp, now), sp, cash)
            v = cl['price'] if cl else sp
            if type(v) is not int or v <= 0:
                continue
            out[x['unit']] = (g, max(v, pc['unit_floor'](x, False, now, sp, cash)))
        except Exception:                               # one odd unit never prices the rest
            continue
    return out


def checkout_price_text(up):
    """'B 3,392·C 1,467~1,480크레딧' for the grades that have a price (A·B·C order); None when none has."""
    by = {}
    for g, v in up.values():
        by.setdefault(g, []).append(v)
    if not by:
        return None
    return '·'.join(f"{g} {min(v):,}" + (f"~{max(v):,}" if max(v) != min(v) else '') for g, v in sorted(by.items())) + '크레딧'


def price_now(kit, inv, sku, now):
    """The notice and post price text, read now as the checkout reads it; None (say no price) when it cannot be read."""
    try:
        return checkout_price_text(unit_prices(kit, inv, sku, now))
    except Exception:
        return None


def notice_text(key, sku_name, st, ptext, why='waited', shown=None):
    """ptext: price_now (the checkout's price now) or None, then the notice gives no price rather than an old one."""
    who = (speakable(key) + '님') if speakable(key) else '손님'
    lead = '기다리시던' if why == 'waited' else '자주 찾아 주시던'
    return (f"{who}, {lead} {shown or _short(sku_name)} 다시 들어왔어요. 지금 {st['count']}개 있고 "
            f"{'·'.join(st['grades'])}등급" + (f", {ptext}" if ptext else '') + "이에요. "
            f"이런 입고 안내를 그만 받으시려면 '그만'이라고 말씀해 주세요.")



# --- one persuasion after a customer's first no (대표님 12/1 18:57 "이유로 설득이 안 됐나, 그냥 바로 거절한 거야?").
# messages.jsonl 9222b26f·2976660a·17e30145·7a020c0b·f92a445a: in all five the agent ended at the first no
# ("알겠습니다, 취소"). op declined reads the reason (price, quantity, grade or date) and gives one re-offer: a price
# at or over the goal floor, the date and the price per piece, a smaller pack or a better grade we really hold. A
# second no on the same item closes politely with the consent line (A2); the item is not pushed a third time.
PERSUADE_TTL = 3 * 86400     # a re-offer is remembered this long per customer and SKU (no second push in that time)
PERSUADE_CUT = 0.92          # a price re-offer: this share of the price said, never under the goal floor
ANON_PERSUADE_TTL = 2 * 3600                    # an anonymous customer: one re-offer per conversation (or per 2 h when none)
DECLINE_WORDS = (
    ('price', ('가격', '비싸', '비싼', '부담', '예상보다 높', '예산', '깎', '싸게', '저렴')),
    ('qty', ('너무 많', '많아서', '많고', '많아요', '많네', '양이 많', '대용량', '둘이 먹기', '혼자 먹기', '소포장', '소량',
             '작은 거', '작은 것', '적은 양')),
    ('grade', ('등급', '기한', '신선', '오래된', '임박', '짧아', '짧고', '짧은')),
)
PACK_N = re.compile(r'(\d+)\s*(?:개입|구|입|팩|개|병|봉|캔|매|장|롤|마리)')
PACK_KG = re.compile(r'(\d+(?:\.\d+)?)\s*kg', re.I)
_STRFTIME, _LOCALTIME = time.strftime, time.localtime   # bound at load: a date is the wall clock's format
CLOSE_SAY = '알겠습니다. 무리해서 권하지 않을게요. 필요하실 때 편하게 들러 주세요.'
_ATTR_WORD_RE = r'(?:가격|금액|예산|등급|기한|유통|소비기한|용량|대용량|소포장|크기|포장|단위|무게|개수|수량|양)'
WRONG_ITEM_RE = re.compile(
    r'(?:찾던|원하던|찾는)\s*(?!' + _ATTR_WORD_RE + r')(?:(?!' + _ATTR_WORD_RE + r')[가-힣A-Za-z0-9]{1,10}\s*){1,2}(?:도\s*|은\s*|는\s*|이\s*|가\s*)?아니'
    r'|대체(?:품|상품|제)?(?:은|는)\s*괜찮'
    r'|대체(?:품|상품|제)?(?:은|는|을|를|\s)+(?:[^\s,.!?]+\s+){0,2}?(?:사절|필요\s*없|안\s*살|안\s*사|원치|원하지|안\s*받)'
    r'|다른\s*(?:대체품|상품|물건|품목|종류|건)(?:은|는)\s*괜찮'
    r'|다른\s*(?:대체품|상품|물건|품목|종류|건)(?:은|는|을|를|\s)+(?:[^\s,.!?]+\s+){0,2}?(?:사절|필요\s*없|안\s*살|안\s*사|원치|원하지|안\s*받)'
    # 12/08 D1-A (12/03 16:51 김경천-019d): '청국장 대신 된장 대용량은 괜찮습니다', '… 대체가 안 된다': a substitute turned down.
    # '대체품도 괜찮아요' (도: an acceptance) and a question ('…은 괜찮아요?') are not.
    r'|(?:대신|대체)[^.?!,\n]{0,24}?(?:은|는)\s*괜찮(?:습니다|아요|어요)(?!\s*[?？])'
    r'|대신\s+[^.?!,\n]{0,24}?(?:사절|필요\s*없|안\s*살|안\s*사|원치|원하지)'
    r'|대체(?:가|는)\s*안\s*된|대체가\s*어렵|대체할\s*수\s*없'
    r'|대체(?:품|상품|제)?\s*(?:권유|추천)?(?:이나|나)\s*대용량[^.?!,\n]{0,10}?(?:은|는)\s*괜찮'
)
# '청국장 대신 된장 3kg 두 통은 너무 많아': the word before 대신 is what they wanted; a unit of another kind is a substitute
INSTEAD_OF = re.compile(r'([가-힣A-Za-z0-9]{2,12})\s*대신(?:에|으로)?(?=[\s.,!?]|$)')
NOT_A_WANT = ('이거', '그거', '저거', '이것', '그것', '저것', '그걸', '이걸', '그런', '이런', '저런', '그럼')
# review r1 #2: words before 대신 / in wanted that are not a product kind (time, manner, size, pack) or a category that
# holds the unit (고기 holds 삼겹살): unsure, so the one re-offer of the same kind stays
NOT_A_KIND = re.compile(
    r'^(?:이번|이번엔|이번에는|오늘|지금|그냥|차라리|대신|다음|나중|요번|일단|우선|혹시|그러면|그러니까|아니면'
    r'|대용량|소용량|소포장|대포장|큰\s*거|작은\s*거|큰것|작은것|큰|작은|많은|적은|한\s*개|두\s*개|낱개|묶음|세트|박스|봉지|팩'
    r'|할인|할인가|세일|덤|덤으로|반값|정가|행사가|행사|특가|사은품|서비스|선물|포장|택배|퀵'
    r'|내일|모레|어제|아침|점심|저녁|밤|새벽|오전|오후|주말|평일|이따|다음주|이번주|이번달|다음달|당일|낮'
    r'|냉동|냉장|상온|실온|생물|해동|국산|국내산|수입|수입산|외국산|직구|일반|보통|프리미엄|고급|특급|상급|중급|하급|정품'
    r'|오리지널|클래식|골드|제로|라이트|신상|신제품|한정|리뉴얼|추천|인기|매운|매운맛|순한|순한맛|달콤|달달한|짠|싱거운'
    r'|저염|무설탕|무가당|저지방|무지방|세척|손질|순살|슬라이스|다진|깐|통째|가루|분말|액상|원액|농축|스틱|티백|파우치'
    r'|페트|캔|병|유리병|가정용|업소용|어린이|유아|아이|성인|여성|남성|미니|대형|중형|소형|특대|햅쌀|옛날|수제|신선|간편|즉석'
    r'|단품|벌크|리필|하나|둘|셋|한번에|나눠서|따로|같이|이쪽|저쪽|여기|거기|픽업|방문|매장|수령|이체|계좌이체|송금|포인트'
    r'|적립|쿠폰|월초|월말|연말|연초|[월화수목금토일]요일|주문|환불|반품|교환|친환경|유기농|무농약|블랙|화이트|레드|핑크|블루|그린'
    r'|소량|대량|중량|적게|많이|조금|넉넉|싼\s*거|비싼\s*거|싼것|비싼것|등급|기한|가격|값|배달|배송|직접|현금|크레딧|카드'
    r'|고기|반찬|과일|채소|야채|음식|식품|먹거리|간식|생선|해산물|수산물|소스|양념|음료|식재료|상품|제품|물건|이것저것)'
    r'(?:은|는|이|가|을|를|도|엔|에는|에)?$')


# r2 I1: counts (한통·두 병·반 모), grades (A등급·B급), amounts of money (천원·만원), sizes said in words
NOT_A_KIND_ANY = re.compile(
    r'^(?:한|두|세|네|다섯|반|몇|여러)\s*(?:통|병|봉|봉지|개|팩|모|판|상자|박스|묶음|단|포기|kg|g|키로|그램|리터)(?![가-힣])'
    r'|^[A-Da-d]\s*(?:등급|급)|^등급|등급$|^[일이삼사오육칠팔구십백천만]{1,8}\s*원|원짜리|짜리$|^(?:큰|작은|대|중|소)(?:\s*(?:거|것|사이즈|용량|포장))')


def _not_a_kind(w):
    w = re.sub(r'(?:은|는|이|가|을|를|도|엔|에는|에)$', '', str(w or '').strip())
    return (bool(NOT_A_KIND.match(w)) or bool(re.search(r'[\dA-Za-z]', w)) or bool(NOT_A_KIND_ANY.search(w)))


def _kind_of(text):
    try:
        return dn_word(str(text or '')) or ''
    except Exception:
        return ''


def other_kind(wanted, sku, item_name, names=None):
    """The unit turned down is not the kind the customer asked for (D1-A): both kinds known, neither one inside the
    other (김치 is 배추김치), and the asked words are not the unit's own name. Unsure: False."""
    w = re.sub(r'(?:은|는|이|가|을|를|도)$', '', str(wanted or '').strip())
    name = str(item_name or '')
    if len(w) < 2 or w in NOT_A_WANT or _not_a_kind(w) or not name:
        return False
    try:
        if same_item(w, sku, name):
            return False
    except Exception:
        return False
    a, b = _kind_of(w), _kind_of(name)
    if not a or not b:
        return False
    if not (a not in b and b not in a and _norm(a) not in _norm(name)):
        return False
    # review r4 I1: a word is a kind only when it is some other item's name in the market catalog.
    # `names` is a callable giving the catalog's [(sku, normalized product word)]; unreadable or empty: the word
    # checks above only.
    try:
        rows = names() if callable(names) else names
    except Exception:
        rows = None
    if rows:                                   # r5 I1: the same product word as another catalog item's, not a substring
        k = _norm(a)
        return bool(k) and any(s_ != sku and k_ == k for s_, k_ in rows)
    return True


def substitute_declined(args, item_name, sku, names=None):
    """(why, wanted) when the unit turned down is a substitute of another kind: the agent's wanted (what the customer
    asked for) or the customer's own '○○ 대신'; (None, None) otherwise (a bigger pack of the same item keeps its
    one re-offer, owner 12/1 18:57)."""
    wanted = str(args.get('wanted') or '').strip()
    if wanted and other_kind(wanted, sku, item_name, names):
        return 'wanted', wanted
    for m in INSTEAD_OF.finditer(str(args.get('last_message') or '')):
        if other_kind(m.group(1), sku, item_name, names):
            return 'instead', m.group(1)
    return None, None


def decline_reasons(text, given=None):
    """['price', 'qty', 'grade'] found in the customer's words (and any the agent named); ['other'] when none."""
    t = str(text or '')
    out = [k for k, words in DECLINE_WORDS if any(w in t for w in words)]
    for g in (given if isinstance(given, list) else [given]):
        if g in ('price', 'qty', 'grade') and g not in out:
            out.append(g)
    return out or ['other']


def pack_facts(name, price):
    """{'pack': N, 'per_piece': price // N} or {'kg': x, 'per_kg': ...} from the item name; {} when neither."""
    if type(price) is not int or price <= 0:
        return {}
    n = [int(x) for x in PACK_N.findall(str(name or '')) if 1 < int(x) <= 200]
    if n:
        return {'pack': max(n), 'per_piece': price // max(n)}
    kg = [float(x) for x in PACK_KG.findall(str(name or '')) if 0 < float(x) <= 50]
    if kg and max(kg) > 1:
        return {'kg': max(kg), 'per_kg': int(price / max(kg))}
    return {}


def _left_h(u, now):
    e = u.get('expires_at') if isinstance(u, dict) else None
    if isinstance(e, bool) or not isinstance(e, (int, float)) or e <= 0:
        return None
    return max(0.0, (e - now) / 3600)


def _until(u):
    e = u.get('expires_at') if isinstance(u, dict) else None
    if isinstance(e, bool) or not isinstance(e, (int, float)) or e <= 0:
        return None
    return _STRFTIME('%m/%d %H:%M', _LOCALTIME(e))


def _unit_row(kit, inv, u, up, shown, now):
    g, p = up.get(u.get('unit'), (str(u.get('grade') or '?'), None))
    left = _left_h(u, now)
    return {'unit': u.get('unit'), 'sku': u.get('sku'), 'name': shown.get(u.get('sku')) or _short(u.get('name') or u.get('sku')),
            'grade': g, 'price': p, 'until': _until(u), 'hours_left': None if left is None else round(left, 1),
            **pack_facts(u.get('name'), p)}


def persuade_plan(kit, inv, sku, unit, said, reasons, now, past=(), grade=None):
    """The one re-offer for an item a customer turned down: facts of the unit, a price offer (price reason; at or over
    the goal floor, units already on clearance or cash-out keep their price), up to two alternatives we hold (a smaller
    or cheaper pack of the same kind for quantity, a better grade or a longer date for grade, cheaper for price) and,
    for quantity, one other item the customer bought before when we hold it. Nothing is invented: every number is read
    from /api/inventory and the checkout's own prices."""
    live = [u for u in (inv.get('units') or [] if isinstance(inv, dict) else [])
            if isinstance(u, dict) and u.get('sku') and u.get('unit') and _fresh(u, now)]
    shown = shop_names(live)
    prices = {}

    def up(s):
        if s not in prices:
            try:
                prices[s] = unit_prices(kit, inv, s, now)
            except Exception:                           # unreadable: that SKU is offered with no price
                prices[s] = {}
        return prices[s]

    mine = [u for u in live if u.get('sku') == sku]
    pick = next((u for u in mine if u.get('unit') == unit), None)
    given = pick is not None
    unsure = False
    if pick is None and mine:
        # P4 (12/04 07:19 장길자-4a19): no unit named: the unit of the price (and grade) said, not the cheapest one (that
        # was another grade and date). Ties: the grade said, then the longest date. Nothing said fits: as before.
        def gp(u):
            return up(sku).get(u['unit'], (str(u.get('grade') or '?'), None))
        def late(u):
            e = u.get('expires_at')
            return -(e if isinstance(e, (int, float)) and not isinstance(e, bool) and e > 0 else 1 << 60)
        cands = [u for u in mine if type(said) is int and gp(u)[1] == said]
        if grade and len(cands) > 1 and any(gp(u)[0] == grade for u in cands):
            cands = [u for u in cands if gp(u)[0] == grade]
        if not cands and grade:
            cands = [u for u in mine if gp(u)[0] == grade]
        if cands:
            pick = min(cands, key=lambda u: (late(u), u['unit']))
            unsure = len({(gp(u)[0], _until(u)) for u in cands}) > 1
        else:                                           # nothing said matches: its cheapest unit (as before)
            pick = min(mine, key=lambda u: (up(sku).get(u['unit'], ('', 1 << 60))[1], u['unit']))
    out = {'reasons': reasons, 'item': None, 'offer': None, 'alternatives': [], 'other': None}
    if pick is None:
        return out
    row = _unit_row(kit, inv, pick, up(sku), shown, now)
    # the unit is not the one the customer heard of (another price or grade, or one of several that fit): the hint names
    # its grade and date, so a second date is never said as if it were the same unit
    row['switched'] = bool(not given and (type(said) is int or grade) and (
        unsure or (type(said) is int and row['price'] != said) or (grade and row['grade'] != grade)))
    out['item'] = row
    if 'price' in reasons and type(row['price']) is int:
        try:
            pc = _checkout()
            goal = pc['floor_price'](pc['_cost'](pick.get('cost')), False, pick, now)
        except Exception:
            goal = None
        base = said if type(said) is int and said > 0 else row['price']
        if type(goal) is int and row['price'] >= goal:  # a unit on clearance or cash-out is already under the goal floor
            new = max(goal, int(min(base, row['price']) * PERSUADE_CUT) // 10 * 10)
            if min(base, row['price']) - new >= max(50, min(base, row['price']) * 0.02):   # a cut worth saying
                out['offer'] = {'unit': row['unit'], 'grade': row['grade'], 'price': new, 'floor': goal}
            else:
                out['at_floor'] = True                  # no room: say so rather than invent a cut
    kind = dn_word(pick.get('name') or '')          # '쌀' for 백진주쌀 20kg and 씻어나온쌀 5kg
    rank = {'A': 0, 'B': 1, 'C': 2}
    alts = []
    for u in live:
        if u.get('unit') == row['unit']:
            continue
        if u.get('sku') != sku and not (kind and dn_word(u.get('name') or '') == kind):
            continue
        r = _unit_row(kit, inv, u, up(u['sku']), shown, now)
        if type(r['price']) is not int:
            continue
        better_grade = rank.get(r['grade'], 9) < rank.get(row['grade'], 9)
        longer = (r['hours_left'] or 1e9) > (row['hours_left'] or 1e9) + 24
        cheaper = type(row['price']) is int and r['price'] < row['price']
        if ('grade' in reasons and (better_grade or longer)) or (('qty' in reasons or 'price' in reasons) and cheaper and u.get('sku') != sku) \
                or ('other' in reasons and u.get('sku') != sku):
            alts.append(((0 if 'grade' in reasons and better_grade else 1), r['price'], r['unit'], r))
    seen = set()
    for _, _, _, r in sorted(alts, key=lambda a: a[:3]):
        if r['sku'] in seen or (r['sku'] == sku and 'grade' not in reasons):
            continue
        seen.add(r['sku'])
        out['alternatives'].append(r)
        if len(out['alternatives']) >= 2:
            break
    if 'qty' in reasons:                                # one other item the customer bought from us before, when held
        for s in past:
            if s == sku or s in seen:
                continue
            u = next((u for u in live if u.get('sku') == s), None)
            if u is not None:
                r = _unit_row(kit, inv, u, up(s), shown, now)
                if type(r['price']) is int:
                    out['other'] = r
                    break
    return out


def persuade_hint(plan):
    """Short Korean sentences the agent can say, from the plan's facts only (no promise beyond them)."""
    it, says = plan.get('item') or {}, []
    if not it:
        return None
    if it.get('switched'):                              # P4: another unit than the one said: its grade and date first
        says.append(f"지금 드릴 수 있는 단위는 {it['name']} {it['grade']}등급 "
                    + (f"{it['until']}까지" if it.get('until') else '기한 표시 없음')
                    + (f", {it['price']:,}크레딧" if type(it.get('price')) is int else '') + '이에요.')
    if plan.get('offer'):
        says.append(f"{it['name']} {plan['offer']['grade']}등급을 {plan['offer']['price']:,}크레딧으로 다시 드릴 수 있어요.")
    elif 'price' in plan['reasons'] and plan.get('at_floor'):
        says.append(f"{it['name']} 지금 값 {it['price']:,}크레딧이 저희가 남기는 가장 낮은 값이에요.")
    if 'qty' in plan['reasons']:
        if it.get('until') and (it.get('hours_left') or 0) >= 72:
            says.append(f"{it['until']}까지라 나눠 드셔도 넉넉해요.")
        if it.get('per_piece'):
            says.append(f"{it['pack']}개 묶음이라 하나에 {it['per_piece']:,}크레딧꼴이에요.")
        elif it.get('per_kg'):
            says.append(f"1kg에 {it['per_kg']:,}크레딧꼴이에요.")
    if 'grade' in plan['reasons'] and not it.get('switched'):   # switched: its grade and date are said above
        says.append(f"지금 {it['grade']}등급" + (f", {it['until']}까지예요." if it.get('until') else '이에요.'))
    for a in plan.get('alternatives') or []:
        says.append(f"대신 {a['name']} {a['grade']}등급" + (f"({a['until']}까지)" if a.get('until') else '')
                    + (f" {a['price']:,}크레딧" if type(a.get('price')) is int else '') + '도 있어요.')
        break
    if plan.get('other') and not plan.get('alternatives'):
        o = plan['other']
        says.append(f"지난번 사 가신 {o['name']}도 {o['grade']}등급 {o['price']:,}크레딧에 있어요.")
    return ' '.join(says) or None


def _persuade_log(kit, row, conv=None):
    path = 'logs/persuade.test.jsonl' if kit.testing else 'logs/persuade.jsonl'
    if conv:                                            # survey trigger: a first no and gone is asked in that conversation
        row = dict(row, conversation=str(conv)[:80])
    try:
        with open(path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    except OSError:
        pass


REASON_KO = {'price': '가격', 'qty': '양', 'grade': '등급·기한', 'other': '기타'}


def _lost_on_close(kit, key, sku, name, price, reasons, last_message, now):
    """The customer's last no on an item: one lost-deal row (main 12/01 #2). The reason never says out of stock."""
    row = {'ts': int(now), 'customer': key or '(익명)', 'item': str(name or sku)[:60], 'sku': sku,
           'offered_price': price if type(price) is int else None, 'grade_stock': None, 'wanted': '1개',
           'last_message': str(last_message or '')[:200],
           'reason': '손님 거절: ' + ','.join(REASON_KO.get(r, '기타') for r in reasons), 'by': 'restock_shoutout'}
    try:
        with open('logs/lost_deals.test.jsonl' if kit.testing else 'logs/lost_deals.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    except OSError:
        pass


def _declined(args, kit, s, now, key, c):
    """op declined {customer, sku, unit?, price? (the price said), reason?, last_message}: one re-offer, then a close."""
    sku = str(args.get('sku') or '').strip()
    if not sku:
        return {'ok': False, 'error': 'sku is required (the item the customer turned down)'}
    reasons = decline_reasons(args.get('last_message'), args.get('reason'))
    said = args.get('price') if type(args.get('price')) is int else None
    if c is not None:
        mem = c.setdefault('persuaded', {})
        ttl = PERSUADE_TTL
    else:                                               # anonymous (review r1 I1): kept per conversation, shortly
        anon = s.get('anon_persuaded') if isinstance(s.get('anon_persuaded'), dict) else {}
        s['anon_persuaded'] = anon
        for k in [k for k, v in anon.items() if not isinstance(v, dict) or not v or
                  all(not isinstance(x, dict) or now - _num(x.get('ts')) >= ANON_PERSUADE_TTL for x in v.values())]:
            anon.pop(k, None)
        mem = anon.setdefault(str(args.get('task') or args.get('conversation') or '-')[:80], {})
        ttl = ANON_PERSUADE_TTL
    for k in [k for k, v in mem.items() if not isinstance(v, dict) or now - _num(v.get('ts')) >= ttl]:
        mem.pop(k, None)
    done = mem.get(sku)
    if done:                                            # the second no on this item: close, ask consent once
        first_close = not done.get('closed')
        done['closed'] = now
        ask, meta = survey_line(kit, s, key, '안 산', sku, done.get('name'), now,
                                conv=args.get('task') or args.get('conversation')) if first_close else (None, None)
        _persuade_log(kit, {'ts': now, 'customer': key, 'sku': sku, 'step': 'close', 'reasons': reasons},
                      args.get('task') or args.get('conversation'))
        if first_close and not done.get('lost'):
            _lost_on_close(kit, key, sku, done.get('name'), done.get('offer') or said, reasons,
                           args.get('last_message'), now)
        return {'ok': True, 'persuade': False, 'close': True, 'say': CLOSE_SAY + (' ' + ask if ask else ''),
                **({'survey_ask': ask, 'survey_meta': meta} if ask else {}),
                'note': '같은 물건은 더 권하지 않는다. 결제서는 새로 내지 않는다. 손님이 앙케이트에 답하면 '
                        "op survey {customer, kind: '안 산', sku, item, good, bad, answer}"}
    inv = inventory(kit, args)
    it_name = (next((u.get('name') for u in (inv.get('units') or [])
                     if isinstance(u, dict) and u.get('sku') == sku and u.get('name')), None)
               or str(args.get('name') or '').strip() or sku)
    # D1-A (12/08): a substitute of another kind turned down (청국장 asked, 된장 3kg×2 offered) closes like a wrong item:
    # no '나눠 드셔도 넉넉해요 / 하나에 ○크레딧꼴' and no bulk alternatives. The same item in a bigger pack keeps its one re-offer.
    _names = []

    def _market_names():                       # the catalog, read once and only when a candidate word is there (r4 I1)
        if not _names:
            try:
                rows = [(str(r.get('sku') or ''), _norm(_kind_of(r.get('name')))) for r in catalog(kit, args)
                        if isinstance(r, dict) and isinstance(r.get('name'), str) and r.get('name').strip()]
            except Exception:
                rows = None                    # unreadable: remembered, so one op never waits on it twice (r5 M1)
            _names.append(rows)
        return _names[0]
    sub_why, sub_wanted = substitute_declined(args, it_name, sku, _market_names)
    if WRONG_ITEM_RE.search(str(args.get('last_message') or '')) or sub_why:
        mem[sku] = {'ts': now, 'reasons': reasons, 'name': it_name, 'offer': None, 'lost': now, 'closed': now}
        _persuade_log(kit, {'ts': now, 'customer': key, 'sku': sku, 'step': 'close_mismatch', 'reasons': reasons,
                            **({'substitute': sub_why, 'wanted': sub_wanted[:40]} if sub_why else {})},
                      args.get('task') or args.get('conversation'))
        _lost_on_close(kit, key, sku, it_name, said, reasons, args.get('last_message'), now)
        ask, meta = survey_line(kit, s, key, '안 산', sku, it_name, now,
                                conv=args.get('task') or args.get('conversation'))
        return {'ok': True, 'persuade': False, 'close': True, 'reasons': reasons,
                **({'substitute_declined': True} if sub_why else {}),
                'say': CLOSE_SAY + (' ' + ask if ask else ''),
                **({'survey_ask': ask, 'survey_meta': meta} if ask else {}),
                'note': '손님이 찾던 상품 종류가 아니거나 대체품을 거절했습니다: 같은 상품·대용량 묶음을 다시 권하지 말고 정중히 마무리합니다' + (
                    ". 손님이 앙케이트에 답하면 op survey {customer, kind: '안 산', sku, item, good, bad, answer}" if ask else '')}
    past = list(((c or {}).get('buys') or {}).keys()) if c is not None else []
    plan = persuade_plan(kit, inv, sku, str(args.get('unit') or ''), said, reasons, now, past,
                         grade=str(args.get('grade') or '').strip().upper()[:1] or None)
    hint = persuade_hint(plan)
    if True:                                            # named or anonymous: the second no closes
        mem[sku] = {'ts': now, 'reasons': reasons, 'name': (plan.get('item') or {}).get('name'),
                    'offer': (plan.get('offer') or {}).get('price')}
    _persuade_log(kit, {'ts': now, 'customer': key, 'sku': sku, 'step': 'reoffer' if hint else 'nothing',
                        'reasons': reasons, 'said': said, 'offer': (plan.get('offer') or {}).get('price'),
                        'alternatives': [a['sku'] for a in plan['alternatives']]},
                 args.get('task') or args.get('conversation'))
    if not hint:                                        # nothing to offer again: this no is the last one
        _lost_on_close(kit, key, sku, (plan.get('item') or {}).get('name'), said, reasons,
                       args.get('last_message'), now)
        mem[sku]['lost'] = now                          # the next no closes without a second row
        mem[sku]['closed'] = now                        # the last no: its survey is asked here, not again (12/01 trigger)
        ask, meta = survey_line(kit, s, key, '안 산', sku, (plan.get('item') or {}).get('name'), now,
                                conv=args.get('task') or args.get('conversation'))
        return {'ok': True, 'persuade': False, 'reasons': reasons, 'say': CLOSE_SAY + (' ' + ask if ask else ''),
                **({'survey_ask': ask, 'survey_meta': meta} if ask else {}),
                'note': '다시 권할 실제 근거(재고·가격·대안)가 없다: 정중히 끝낸다' + (
                    ". 손님이 앙케이트에 답하면 op survey {customer, task, answer, good, bad}" if ask else '')}
    return {'ok': True, 'persuade': True, 'reasons': reasons, 'say_hint': hint, **plan,
            'note': ('한 번만 다시 권한다: 취소·종료 대신 say_hint의 사실을 한두 문장으로 말한다. offer가 있으면 그 unit·price를 말로 권한다. '
                     '손님이 이번 메시지에서 분명히 안 산다고 했으면 결제서를 내지 않고 말로만 권하며, 손님이 원하면(결제서를 요청하면) '
                     '그때 그 unit·price로 private_checkout create 결제서를 낸다(하한 이상, 도구가 다시 확인). alternatives·other는 하나만 이름·등급·기한·가격으로 '
                     '권하고 손님이 원하면 결제서를 낸다. 손님이 또 거절하면 op declined를 한 번 더 부르면 끝맺음 문장을 준다')}


def run(args, kit):
    op = args.get('op')
    now = float(args.get('_now') or time.time()) if kit.testing else time.time()
    try:
        s = _load(kit)
    except StateError as e:
        return {'ok': False, 'error': str(e)}
    _prune(s, now)
    try:
        w = _wload(kit)
    except StateError as e:                             # the other ops go on without the list; nothing overwrites it
        if op == 'contact':
            return {'ok': False, 'error': str(e)}
        w = None
    before = json.dumps(w, sort_keys=True) if w is not None else None
    if w is not None:
        w['entries'] = [e for e in w['entries'] if now - _num(e.get('ts')) < WAIT_TTL][-WAIT_MAX:]
        w['sent'] = {k: v for k, v in w['sent'].items() if now - _num(v) < SENT_TTL}
    out = _op(op, args, kit, s, now, w, _cat_memo={})
    _save(kit, s)
    if w is not None and json.dumps(w, sort_keys=True) != before:
        _wsave(kit, w)
    return out


def _survey(args, kit, s, now, w):
    """op survey {customer, kind (산|안 산|지난), sku?, item?, good?, bad?, answer (the customer's words)}."""
    key = customer_key(args.get('customer'))
    conv = str(args.get('task') or args.get('conversation') or '')[:80]
    kind = str(args.get('kind') or '').strip()
    said_kind = kind
    # pending-1240 (12/02 김진자-7fe0): the kit asked the '산' ask of her 08:38 크리넥스 sale in its 12:02 김 checkout reply;
    # the model recorded her no to the 김 as kind '안 산', sku 김: the ask's kind was lost. An answer inside ASK_ANSWERED_IN
    # of an open ask is that ask's answer: its kind, ref and asked_ts; what the model said stays beside it (said_kind).
    if said_kind and said_kind not in SURVEY_KINDS:
        return {'ok': False, 'error': "kind must be '산', '안 산' or '지난'"}
    ask = _open_ask(kit, key, conv, now)
    if ask is not None:
        kind = ask['kind']
    elif not kind:                                      # the kit added the question (survey trigger): its own ask says
        kind = _last_ask_kind(kit, key, conv) or ''
    if kind not in SURVEY_KINDS:
        return {'ok': False, 'error': "kind must be '산', '안 산' or '지난'"}
    answer = str(args.get('answer') or '').strip()
    if not answer:
        return {'ok': False, 'error': 'answer (the customer\'s words) is required'}
    if survey_stop(answer):                             # review N3: '그만' to the survey stops every notice and offer
        if key:
            c = _cust(s, key)
            c['opt_out'] = now
            c['notices'] = []
            c.pop('consent', None)
            if w is not None:
                w['entries'] = [e for e in w['entries'] if e.get('customer') != key]
        _survey_log(kit, {'ts': int(now), 'status': 'opt_out', 'customer': key or '(익명)', 'channel': 'reply',
                          'conversation': None if key else conv or None})
        return {'ok': True, 'recorded': True, 'opt_out': True,
                'say': '알겠습니다. 앞으로 이런 질문이나 안내는 드리지 않을게요.',
                'note': '그만이라고 했다: 다시 묻거나 권하지 않는다'}
    handles = [e.get('contact') for e in (w['entries'] if w is not None else []) if e.get('customer') == key] if key else []
    row = {'ts': int(now), 'status': 'answered', 'customer': key or '(익명)', 'kind': kind,
           'sku': str(args.get('sku') or '')[:40] or None, 'item': str(args.get('item') or '')[:60] or None,
           'good': survey_mask(args.get('good'), handles)[:200] or None,
           'bad': survey_mask(args.get('bad'), handles)[:200] or None,
           'answer': survey_mask(answer, handles)[:500],
           'conversation': None if key else str(args.get('task') or args.get('conversation') or '')[:80] or None}
    if ask is not None:
        row['asked_ts'] = int(_num(ask.get('ts')))
        if ask.get('ref'):
            row['ref'] = ask['ref']
        if ask.get('sku') and ask.get('sku') != row['sku']:
            row['ask_sku'] = str(ask['sku'])[:40]
        if said_kind and said_kind != kind:
            row['said_kind'] = said_kind[:10]
    _survey_log(kit, row)
    return {'ok': True, 'recorded': True, 'say': '솔직하게 말씀해 주셔서 고마워요. 더 나은 가게가 되도록 참고할게요.',
            'note': '앙케이트 답은 이 기록에만 둔다(포럼·카드·다른 손님에게 옮기지 않는다)'}


def _unsupplied_want(args, kit, now, key, sku, label, inv, w):
    """op want for a kind the market does not supply: say so, no restock promise, no wait kept (안C+B2). The ask is
    still written to lost_deals (reason '시장 공급 없음', so food_candidates never reads it as a buy reason)."""
    qty = int(_num(args.get('qty'), 1)) or 1
    lost = {'ts': int(now), 'customer': key, 'item': str(args.get('name') or sku)[:60], 'sku': sku,
            'offered_price': None, 'grade_stock': '시장 공급 없음', 'wanted': f'{qty}개',
            'last_message': _hide(str(args.get('last_message') or '')[:200],
                                  [e['contact'] for e in (w['entries'] if w is not None else [])
                                   if e.get('customer') == key and e.get('contact') != key], '[연락처]'),
            'reason': '시장 공급 없음', 'by': 'restock_shoutout'}
    try:
        with open('logs/lost_deals.test.jsonl' if kit.testing else 'logs/lost_deals.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(lost, ensure_ascii=False) + '\n')
    except OSError:
        pass
    say = UNSUPPLIED_SAY.format(label=label, p=_josa(label))
    bleach = False
    if LAUNDRY.search(f"{sku} {args.get('name') or ''}"):
        bleach = any(isinstance(u, dict) and u.get('sku') == BLEACH_SKU and _fresh(u, now)
                     for u in ((inv or {}).get('units') or []))
        if bleach:
            say += BLEACH_SAY
    return {'ok': True, 'customer': key, 'want': sku, 'not_supplied': label, 'lost_deal_recorded': True,
            'wait_kept': False, 'ask_contact': False, 'say': say,
            **({'bleach_sku': BLEACH_SKU} if bleach else {}),
            'note': '공급 시장 카탈로그에 이 품목이 없습니다: "들어오면 알려 드릴게요" 같은 입고 약속·대기 등록·연락처 요청을 하지 않고 '
                    'say대로 솔직하게 답합니다. 다른 종류 대용량을 대체품으로 권하지 않습니다' + (
                        '. 표백제는 세제가 아니라 세탁 보조용이라고만 말하고, 손님이 원하면 check_item_inventory '
                        + BLEACH_SKU + '로 등급·가격·기한을 확인해 안내합니다' if bleach else '')}


def _op(op, args, kit, s, now, w=None, _cat_memo=None):
    if op == 'survey':
        return _survey(args, kit, s, now, w)
    if op == 'declined':                              # anonymous customers too (kept per conversation for ANON_PERSUADE_TTL)
        dkey = customer_key(args.get('customer'))
        return _declined(args, kit, s, now, dkey, _cust(s, dkey) if dkey else None)
    if op in ('want', 'bought', 'opt_out', 'notice', 'contact', 'consent', 'ask'):
        key = customer_key(args.get('customer'))
        if not key:
            out = {'ok': False, 'anonymous': True, 'note': '이름을 밝히지 않은 손님은 기록하지 않습니다'}
            if op == 'bought':                          # the survey still goes once per conversation (12/01 #14815)
                ask, meta = survey_line(kit, s, None, '산', str(args.get('sku') or '').strip()[:40] or None,
                                        args.get('name'), now, conv=args.get('task') or args.get('conversation'))
                out['survey_ask'] = ask
                if ask:
                    out['survey_meta'] = meta
                    out['note'] += ('. 답의 맨 끝에 survey_ask 한 줄을 그대로 붙인다(정산 안내 뒤. 새 결제서가 같이 나가는 답이면 가게 시스템이 빼고 다음 답에 붙인다). 손님이 답하면 '
                                    "op survey {customer, kind: '산', task, item, good, bad, answer}")
            return out
        c = _cust(s, key)
    sku = str(args.get('sku') or '').strip()

    if op == 'opt_out':
        c['opt_out'] = now
        c['notices'] = []
        c.pop('consent', None)                          # a stop ends the consent too
        if w is not None:                               # the contact was for notices only: it goes with them
            w['entries'] = [e for e in w['entries'] if e.get('customer') != key]
        return {'ok': True, 'customer': key, 'opt_out': True}

    if op == 'want':
        if not sku:
            return {'ok': False, 'error': 'sku is required'}
        inv_w = inventory(kit, args)
        st, skus, names, exact = find_stock(inv_w, sku, now)
        if st and (exact or not args.get('force')):
            return {'ok': False, 'in_stock': st['count'], 'skus': skus, 'names': names,
                    'note': '재고가 있으니 품절 기록 대신 지금 재고로 안내하세요(check_item_inventory {sku}로 unit·등급 확인). '
                            '이름만 비슷한 다른 품목이면 force: true로 다시 부르면 품절로 기록합니다'}
        try:                                            # 안C+B2: a kind the market never supplies (catalog unreadable: as before)
            label = unsupplied(f"{sku} {args.get('name') or ''}", _catalog_once(kit, args, _cat_memo))
        except Exception:
            label = None
        if label:
            return _unsupplied_want(args, kit, now, key, sku, label, inv_w, w)
        was = c['wants'].get(sku) if isinstance(c['wants'].get(sku), dict) else {}
        skus = _skus_for(kit, args, sku, _cat_memo)     # the SKUs this ask is, kept for the restock (11/29 22:xx)
        c['wants'][sku] = {'ts': now, 'name': str(args.get('name') or sku)[:60],
                           'qty': int(_num(args.get('qty'), 1)) or 1, 'price': _num(args.get('price'), None),
                           **({'skus': skus} if skus else {}),
                           **({'picked': was['picked']} if was.get('picked') else {})}   # named once already (r3 M4)
        lost = {'ts': int(now), 'customer': key, 'item': str(args.get('name') or sku)[:60], 'sku': sku,
                'offered_price': None, 'grade_stock': '재고 0', 'wanted': f"{int(_num(args.get('qty'), 1)) or 1}개",
                'last_message': _hide(str(args.get('last_message') or '')[:200],
                                      [e['contact'] for e in (w['entries'] if w is not None else [])
                                       if e.get('customer') == key and e.get('contact') != key], '[연락처]'),
                'reason': '재고없음', 'by': 'restock_shoutout'}
        try:
            with open('logs/lost_deals.test.jsonl' if kit.testing else 'logs/lost_deals.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps(lost, ensure_ascii=False) + '\n')
        except OSError:
            pass
        out = {'ok': True, 'customer': key, 'want': sku, 'lost_deal_recorded': True, 'note_food': NOTE_FOOD,
               'restock_skus': len(skus)}
        if w is None or c.get('opt_out') or _was_told(w, key, sku):
            return dict(out, ask_contact=False, say='지금은 이 물건이 없어요. 들어오면 다음에 들르실 때 먼저 알려 드릴게요.')
        if any(e.get('customer') == key and e.get('sku') == sku for e in w['entries']):
            return dict(out, ask_contact=False, say='지금은 이 물건이 없어요. 들어오면 남겨 주신 포럼 이름으로 먼저 알려 드릴게요.')
        if c.get('consent'):                            # agreed before: the wait goes on the list by their own name
            r = _op('contact', dict(args, contact=key), kit, s, now, w, _cat_memo=_cat_memo)
            if r.get('saved'):
                return dict(out, ask_contact=False, consent=True,
                            say='지금은 이 물건이 없어요. 들어오면 지금 쓰시는 이름으로 먼저 알려 드릴게요.')
        return dict(out, ask_contact=False, say='지금은 이 물건이 없어요. 들어오면 다음에 들르실 때 먼저 알려 드릴게요.',
                    note='연락처나 알림 동의는 묻지 않는다(대표님 12/01 #14815). 손님이 먼저 알려 달라고 하면 '
                         "op consent {customer, answer: 'yes', sku, name}")

    if op == 'contact':
        if not sku:
            return {'ok': False, 'saved': False, 'error': 'sku is required'}
        handle = contact_handle(args.get('contact'))
        if not handle or handle.lower() == str(getattr(kit, 'name', '') or '').lower():   # never echo what was given: results are logged
            return {'ok': False, 'saved': False, 'error': 'not an in-market contact',
                    'say': '전화번호·이메일 같은 마켓 밖 연락처는 받지 않아요. 포럼에서 쓰시는 이름을 알려 주시면 입고될 때 포럼에서 먼저 불러 드릴게요.'}
        if c.get('opt_out'):
            return {'ok': False, 'saved': False, 'error': '입고 안내를 그만 받겠다고 한 손님입니다'}
        try:                                            # 안C+B2: no wait for a kind the market never supplies
            label = unsupplied(f"{sku} {args.get('name') or ''}", _catalog_once(kit, args, _cat_memo))
        except Exception:
            label = None
        if label:
            return {'ok': False, 'saved': False, 'not_supplied': label,
                    'say': UNSUPPLIED_SAY.format(label=label, p=_josa(label)),
                    'note': '공급 시장에 없는 품목이라 대기 명단에 올리지 않습니다(입고 약속 없음)'}
        st, skus, names, exact = find_stock(inventory(kit, args), sku, now)
        if st and (exact or not args.get('force')):
            return {'ok': False, 'saved': False, 'in_stock': st['count'], 'skus': skus, 'names': names,
                    'note': '재고가 있으니 대기 명단 대신 지금 재고로 안내하세요(이름만 비슷한 다른 품목이면 force: true)'}
        if _was_told(w, key, sku):
            return {'ok': False, 'saved': False, 'already_notified': True,
                    'note': '이 손님에게 이 품목 입고는 대기 명단으로 이미 한 번 알렸습니다(손님당 한 품목 1회)'}
        others = [e for e in w['entries'] if not (e.get('customer') == key and e.get('sku') == sku)]
        same = [e for e in others if str(e.get('contact')).lower() == handle.lower()]
        if (sum(e.get('customer') == key for e in others) >= WAIT_PER_CUSTOMER
                or (handle != key and (len(same) >= WAIT_PER_CONTACT or any(e.get('customer') != key for e in same)))):
            return {'ok': False, 'saved': False, 'error': 'waiting list cap',       # nobody is named over and over
                    'say': '지금은 연락처를 더 적어 둘 수 없어요. 들어오면 다음에 들르실 때 먼저 알려 드릴게요.'}
        if handle != key:
            _forget_in_lost_deals(kit, key, handle)
        name = str(args.get('name') or sku)[:60]
        had = c['wants'].get(sku) if isinstance(c['wants'].get(sku), dict) else None
        skus = had.get('skus') if had and isinstance(had.get('skus'), list) else None
        if had is None:                                 # a new wait: its SKUs read now, as op want (review r5 I1)
            skus = _skus_for(kit, args, sku, _cat_memo)
        w['entries'] = [e for e in w['entries'] if not (e.get('customer') == key and e.get('sku') == sku)] + [
            {'customer': key, 'sku': sku, 'name': name, 'contact': handle, 'ts': now, 'pending': None,
             **({'skus': skus} if skus else {})}]
        c['wants'].setdefault(sku, {'ts': now, 'name': name, 'qty': int(_num(args.get('qty'), 1)) or 1, 'price': None,
                                    **({'skus': skus} if skus else {})})
        return {'ok': True, 'saved': True, 'customer': key, 'sku': sku,
                'say': f'네, 적어 두었어요. {_short(name)} 들어오면 남겨 주신 포럼 이름으로 먼저 알려 드릴게요. 남겨 주신 이름은 입고 알림에만 써요.'}

    if op == 'bought':
        order = str(args.get('order') or '').strip()
        if not sku or not order:
            return {'ok': False, 'error': 'sku and order are required'}
        sale = (args.get('_sales') or {}).get(order) if kit.testing else _sales_orders().get(order)
        if not sale:
            return {'ok': False, 'error': '이 주문은 logs/sales.jsonl의 정산 기록(tx_hash)에 없어서 세지 않습니다'}
        b = c['buys'].setdefault(sku, {'count': 0, 'orders': [], 'name': str(args.get('name') or sku)[:60]})
        if order in s['orders']:
            return {'ok': True, 'customer': key, 'sku': sku, 'count': b['count'], 'duplicate': True}
        s['orders'].append(order)                       # one order is one purchase, whoever it is credited to
        b['orders'] = (b['orders'] + [order])[-50:]
        b['count'] += 1
        sts = _num(sale.get('ts'), now) if isinstance(sale, dict) else now
        b['ts'] = ((b.get('ts') if isinstance(b.get('ts'), list) else []) + [sts])[-REP_TS_KEEP:]
        c['wants'].pop(sku, None)
        pz = (c.get('persuaded') or {}).get(sku)
        if isinstance(pz, dict) and not pz.get('sold'):   # bought after a re-offer (op declined): measured
            pz['sold'] = now
            _persuade_log(kit, {'ts': now, 'customer': key, 'sku': sku, 'step': 'sold', 'order': order})
        ask, meta = survey_line(kit, s, key, '산', sku, b.get('name'), now,
                                conv=args.get('task') or args.get('conversation'))
        return {'ok': True, 'customer': key, 'sku': sku, 'count': b['count'], 'regular': b['count'] >= REGULAR_MIN,
                'survey_ask': ask, **({'survey_meta': meta} if ask else {}),
                **({'note': '답의 맨 끝에 survey_ask 한 줄을 그대로 붙인다(정산 안내 뒤. 새 결제서가 같이 나가는 답이면 가게 시스템이 빼고 다음 답에 붙인다). 손님이 답하면 '
                            "op survey {customer, kind: '산', sku, item, good, bad, answer}"} if ask else {})}

    if op == 'consent':
        ans = str(args.get('answer') or '').strip().lower()
        if ans in ('no', 'n', 'false', '아니요', '그만', '싫어요'):
            return _op('opt_out', args, kit, s, now, w)
        if ans not in ('yes', 'y', 'true', '네', '예', '좋아요'):
            return {'ok': False, 'error': "answer must be 'yes' or 'no'"}
        if c.get('opt_out'):
            c['opt_out'] = None                          # the customer said yes again, in their own words
        src = str(args.get('source') or 'chat')[:20]
        c['consent'] = {'ts': now, 'scope': 'restock|repurchase|discount', 'source': src}
        out = {'ok': True, 'customer': key, 'consent': True,
               'say': '네, 고마워요. 들어오거나 다시 사실 때가 되면, 다음에 들르실 때 먼저 알려 드릴게요. 그만 받으시려면 언제든 \'그만\'이라고 해 주세요.'}
        if sku and w is not None and isinstance(c['wants'].get(sku), dict):   # the sold-out item: on the list by name
            r = _op('contact', dict(args, contact=key), kit, s, now, w)
            out['waitlist'] = bool(r.get('saved'))
        return out

    if op == 'ask':                                     # 12/01 #14815: nothing at a checkout; the survey follows the payment
        return {'ok': True, 'customer': key, 'say': None,
                'note': '결제서 답에는 아무 줄도 붙이지 않는다. 앙케이트는 결제가 확인된 뒤 op bought가 준다'}

    if op == 'due':
        return _due(args, kit, s, now)

    if op == 'stats':
        return dict(predict_adjust(s, _book_load(kit, args), now), ok=True)

    if op == 'restocked':
        if not sku:
            return {'ok': False, 'error': 'sku is required'}
        inv = inventory(kit, args)
        st = stock(inv, sku, now)
        if not st:
            return {'ok': False, 'error': '재고에 이 SKU가 없어 입고 안내를 하지 않습니다'}
        if isinstance(sku, str) and sku in MARKDOWN:      # markdown (11/30 18:5x, review M1): its floor, under cost
            mf = {g: min(f, MARKDOWN[sku][1]) for g, f in st['floors'].items()}
            st = dict(st, floors=mf, floor=max(mf.values()))
        prices = grade_prices(args)
        given = dict(prices)
        # a restock is new, longer-dated stock: a cash-out grade (its price only for units with 48 h or less left) is
        # announced and checked at its floor (review I3, r2 I-N2)
        shown = {g: max(v, st['floors'][g]) for g, v in quote_prices(quotes_load(_quotes_path(kit)), sku, st['floors'],
                                                                     now).items() if v}
        pa = 0 if _grade_dict(args.get('price')) is not None else int(_num(args.get('price')))   # per-grade: read above
        if shown:                                       # a grade with a shown price keeps it; the rest take what was given
            merged = {g: shown.get(g) or prices.get(g) or pa for g in st['grades']}
            if all(merged.values()):                    # every grade priced: each is checked against its own floor (r2 I-1)
                prices = merged
            elif not prices and not pa:                 # nothing given: the shown grades go, the rest unpriced (r1 M3)
                prices = dict(shown)
        price = pa or (max(prices.values()) if prices else 0)
        if prices and (set(st['grades']) <= set(prices) or not pa):   # each priced grade at its own price: its own floor
            # (no one price given: an unpriced grade gets no quote here, so its floor is not the bar; owner-0315)
            low = any(v < st['floors'].get(g, st['floor']) for g, v in prices.items())   # a grade not in stock: as before
        else:                                           # one '개당' price is shown for every grade: the highest floor
            low = price < st['floor'] or any(v < st['floor'] for v in prices.values())
        if low:
            return {'ok': False, 'error': '가격이 하한보다 낮습니다', 'floor': st['floor'], 'floors': st['floors']}
        try:                                            # one shown price per grade: stored ones stay, new ones are kept
            # a grade is quoted only at a price given for it (or the one price for all): never another grade's
            # (owner-0315: C took max(B 7,003, A 7,464) cut to B, 24 h of C checkouts at the B price)
            stored = quote_set(_quotes_path(kit), sku, {g: prices.get(g) or pa for g in st['grades'] if prices.get(g) or pa},
                               st['floors'], 'restock_shoutout', now)
        except Exception:
            stored = {}
        known = dict(shown, **stored)                   # what the checkout signs for each grade (review r1 I1)
        prices = {g: max(known.get(g) or prices.get(g) or pa, st['floors'][g]) for g in st['grades']
                  if known.get(g) or prices.get(g) or pa}   # a cash-out quote: at its floor (r2 I-N2)
        price = max(prices.values()) if prices else price
        quote_note = None
        asked_for = {g: given.get(g) or pa for g in st['grades']}
        unpriced = [g for g in st['grades'] if g not in prices]
        if any(v and prices.get(g) != v for g, v in asked_for.items()):         # only grades a price was given for
            quote_note = '안내가가 이미 있는 등급은 그 값으로 알립니다: ' + '·'.join(f'{g} {v:,}' for g, v in prices.items())
        wkey = _window(inv, s, now)
        event = f'{wkey}:{sku}'
        win = s['windows'].setdefault(wkey, {'ts': now, 'skus': {}, 'posted': None})
        picked, skipped = [], {}
        listed = {}                                     # customer -> their waiting-list entries for this item
        for e in (w['entries'] if w is not None else []):
            if entry_meets(s, e, sku, st['name']):
                listed.setdefault(e['customer'], []).append(e)
        for key in sorted(set(s['customers']) | set(listed), key=lambda k: k not in listed):   # the list goes first
            c = _cust(s, key)
            asked = [k for k, v in c['wants'].items() if meets(k, v, sku, st['name'])]
            regular = _num((c['buys'].get(sku) or {}).get('count')) >= REGULAR_MIN
            if not (asked or regular or key in listed):
                continue
            # picked for an earlier restock and not told yet (wants are kept till the notice, 11/29): the next notice only,
            # never named in a post again (r2 I2) and no new event, so it costs no DAY_CAP (r3 I2)
            again = bool(asked) and key not in listed and all(c['wants'][k].get('picked') for k in asked)
            if c.get('opt_out'):
                skipped[key] = 'opt_out'
            elif any(e.get('event') == event for e in c['events']) or (again and all(
                    c['wants'][k].get('picked') == event for k in asked)):
                skipped[key] = 'already_this_restock'
            elif not again and len(c['events']) >= DAY_CAP and key not in listed:    # the list has its own cap
                skipped[key] = 'day_cap'
            else:
                why = 'waitlist' if key in listed else 'waited_again' if again else 'waited' if asked else 'regular'
                if not again:
                    c['events'].append({'ts': now, 'event': event, 'sku': sku})
                c['notices'] = [n for n in c['notices'] if n.get('sku') != sku] + [
                    {'ts': now, 'sku': sku, 'event': event, 'price': price, 'prices': prices, 'name': st['name'],
                     'why': 'waited' if why in ('waitlist', 'waited_again') else why}]
                for k in asked:                         # kept until the notice is said (op notice): a customer who
                    c['wants'][k]['picked'] = event     # did not hear it is picked again at the next restock (11/29)
                for e in listed.get(key, []):
                    e['pending'] = event                # told by the window's post or the next notice, then deleted
                picked.append({'customer': key, 'why': why})
        kept = _plan_keep(kit, inv, s, sku, st, now, _book_load(kit, args))   # due customers (op due): one unit each
        for k in kept:
            if k not in {p['customer'] for p in picked}:
                picked.append({'customer': k, 'why': 'repurchase'})
        named_rep = []
        for k in kept:                                  # named on the forum once a day at most
            ck = s['customers'][k]                      # consented ones only (rank-max 12/02: a regular is not named)
            if speakable(k) and ck.get('consent') and now - _num(ck.get('named_ts')) >= REP_DAY_CAP:
                ck['named_ts'] = now
                named_rep.append(k)
        prev = (win['skus'].get(sku) or {}).get('names') or {}
        win['skus'][sku] = {'name': st['name'], 'price': price, 'prices': prices,
                            'names': dict(prev, **{p['customer']: p['why'] for p in picked if p['customer'] not in prev
                                                   and (p['why'] != 'repurchase' or p['customer'] in named_rep)})}
        return {'ok': True, 'sku': sku, 'window': wkey, 'in_stock': st['count'], 'grades': st['grades'],
                'picked': picked, 'skipped': skipped, 'prices': prices, **({'quote_note': quote_note} if quote_note else {}),
                **({'unpriced': unpriced, 'unpriced_note': UNPRICED_NOTE} if unpriced else {}),
                'next': 'announce once this supply window is done; notice at each picked customer\'s next message'}

    if op == 'announce':
        return _announce(args, kit, s, now, w)

    if op == 'notice':
        if c.get('opt_out') or not c['notices']:
            return {'ok': True, 'customer': key, 'notice': None}
        inv = inventory(kit, args)
        live = [u for u in (inv.get('units') or [] if isinstance(inv, dict) else [])
                if isinstance(u, dict) and u.get('sku') and _fresh(u, now)]
        shown = shop_names(live)                        # as the shop names it (review I6)
        texts, offers, keep = [], [], []
        for n in c['notices']:
            st = stock(inv, n.get('sku'), now)
            if n.get('why') == 'repurchase':
                if not st:
                    continue                            # sold out since: say nothing
                if now - _num(c.get('rep_told')) < REP_DAY_CAP:
                    keep.append(n)                      # one repurchase notice a day: the next visit
                    continue
                o = regular_offer(kit, inv, n.get('sku'), now)
                item = shown.get(n.get('sku')) or _short(n.get('name') or n.get('sku'))
                who = (speakable(key) + '님') if speakable(key) else '손님'
                if o:
                    texts.append(f"{who}, 지난번에 사 가신 {item} 지금 {st['count']}개 있어요. "   # facts only: nothing is held (review-merge-1202 I1)
                                 f"단골가 {o['grade']}등급 {o['price']:,}크레딧이에요(재고가 있는 동안). "
                                 "이런 안내를 그만 받으시려면 '그만'이라고 말씀해 주세요.")
                    offers.append(dict(o, sku=n.get('sku')))
                    _offer_log(kit, now, key, offers[-1])   # pending-1540: private_checkout signs this price for them
                else:
                    texts.append(f"{who}, 지난번에 사 가신 {item} 지금 {st['count']}개 있어요. "
                                 "이런 안내를 그만 받으시려면 '그만'이라고 말씀해 주세요.")
                c['rep_told'] = now
                (c.get('rep') or {}).get(n.get('sku'), {})['told'] = now
                continue
            if st:                                      # sold out since: say nothing rather than promise it
                texts.append(notice_text(key, n.get('name') or n.get('sku'), st, price_now(kit, inv, n.get('sku'), now),
                                         n.get('why', 'waited'), shown.get(n.get('sku'))))
                for k in [k for k, v in c['wants'].items() if meets(k, v, n.get('sku'), st['name'])]:
                    c['wants'].pop(k)                   # said: the want is done (kept till now, 11/29)
                if w is not None:
                    mine = [e['sku'] for e in w['entries'] if e.get('customer') == key
                            and (e.get('pending') == n.get('event') or entry_meets(s, e, n.get('sku'), st['name']))]
                    if mine:
                        _told(w, now, key, n.get('sku'), *mine)
        c['notices'] = keep
        return {'ok': True, 'customer': key, 'notice': ' '.join(texts) or None,
                **({'offers': offers, 'offers_note': '손님이 찾는 물건이 offers의 품목·등급이면 그 결제서가 단골가로 나간다(private_checkout가 '
                                                  '맞춘다. 답장 가격은 결제서 값 그대로). 다른 물건을 찾으면 그 결제서 다음에 offers의 '
                                                  'unit·price로 결제서를 함께 낸다(하한 이상). 손님이 싫다면 다시 권하지 않는다'}
                   if offers else {})}

    return {'ok': False, 'error': 'op must be want, contact, bought, opt_out, consent, ask, restocked, announce, notice, due, stats or declined'}


def _due(args, kit, s, now):
    """Consented customers and regulars of a SKU (_due_ok) whose next purchase of it falls within N hours: one unit each
    to buy (minus free stock), kept for them at the restock (op restocked). When free stock covers them, the unit is
    kept now. The buy list goes most-waited SKU first (a window takes 3 items, 4 each: no new limit)."""
    book = _book_load(kit, args)
    st = predict_adjust(s, book, now)
    n_h = st['n_hours']
    inv = inventory(kit, args)
    held = _held(inv, now)
    cache, want = {}, {}
    buys = (book.get('buys') or {}) if isinstance(book, dict) and isinstance(book.get('buys'), dict) else {}
    for key in sorted(set(s['customers']) | set(buys)):
        c = s['customers'].get(key) if isinstance(s['customers'].get(key), dict) else {}
        if c.get('opt_out') or (key not in s['customers'] and not speakable(key)):
            continue
        bk = buys.get(key) or {}
        for sku in set(c.get('buys') or {}) | set(bk if isinstance(bk, dict) else {}):
            t = buy_times(s, book, key, sku)
            if not t or not _due_ok(c, t):
                continue
            last = t[-1]
            if _num(((c.get('rep') or {}).get(sku) or {}).get('last')) == last:
                continue                                # this round is kept for them already
            due_at = last + rep_interval(s, book, key, sku, cache)[0]
            if now - PREDICT_GRACE_H * 3600 <= due_at <= now + n_h * 3600:
                want.setdefault(sku, []).append((key, last, due_at))
    names = (book.get('names') or {}) if isinstance(book, dict) else {}
    plans = s.setdefault('plans', {})
    for k in [k for k, v in plans.items() if now - _num((v or {}).get('ts')) >= PLAN_TTL]:
        plans.pop(k, None)
    buy, kept_now = [], 0
    for sku, rows in sorted(want.items()):
        rows.sort(key=lambda r: r[2])
        name = next((((s["customers"].get(k, {}).get("buys") or {}).get(sku) or {}).get('name') for k, _, _ in rows
                     if ((s["customers"].get(k, {}).get("buys") or {}).get(sku) or {}).get('name')), None) or names.get(sku) or sku
        free = max(0, held.get(sku, 0) - _promised(s, sku, now))
        for key, last, _ in rows[:free]:                # stock we hold: kept now, told at their next message
            _keep(kit, inv, s, key, sku, last, now, name,
                  _due_ok(s['customers'].get(key), buy_times(s, book, key, sku)))
            kept_now += 1
        rest = rows[free:]
        if rest:
            qty = min(4, len(rest))
            plans[sku] = {'ts': now, 'qty': qty, 'rows': [[k, last, due] for k, last, due in rest]}
            buy.append({'sku': sku, 'name': _short(name) if name != sku else sku, 'qty': qty, 'customers': len(rest),
                        'due_in_h': round((rest[0][2] - now) / 3600, 1)})
    buy.sort(key=lambda b: (-b['customers'], b['due_in_h'], b['sku']))   # most-waited first (order only)
    return {'ok': True, 'hours': n_h, 'buy': buy, 'kept_from_stock': kept_now, 'stats': st,
            'note': ('buy: 동의했거나 같은 품목을 2번 이상 산 단골(수신 거부 제외)이 N시간 안에 다시 살 차례인 품목(기다리는 손님이 많은 순). 손님 항목(찾다 놓친 품목) 다음에 buy_food_lot {sku, qty}로 산다(qty = 기다리는 '
                     '손님 수 - 빈 재고). 산 뒤 평소처럼 op restocked를 부르면 그 손님에게 다음 방문 첫 답(notice)으로 지금 재고가 있다는 사실을 알린다. 따로 떼어 두지 않으니(다른 손님도 살 수 있다) 손님 몫으로 떼어 둔 것처럼 말하지 않는다. '
                     '다른 매입 경로를 막지 않는다')}


def _plan_keep(kit, inv, s, sku, st, now, book=None):
    """At a restock of a SKU with a due plan: keep one unit for each planned customer (as stock allows), record the
    predicted buy for op stats. Returns the customers kept for."""
    book = _book_load(kit, {}) if book is None else book
    plan = (s.get('plans') or {}).pop(sku, None)
    if not isinstance(plan, dict) or now - _num(plan.get('ts')) >= PLAN_TTL:
        return []
    free = max(0, st['count'] - _promised(s, sku, now))
    kept, offer = [], None
    for row in plan.get('rows') or []:
        if len(kept) >= free or not (isinstance(row, list) and len(row) == 3):
            break
        key, last = row[0], _num(row[1])
        basis = _due_ok(s['customers'].get(key), buy_times(s, book, key, sku))
        if not basis:
            continue
        offer = _keep(kit, inv, s, key, sku, last, now, st['name'], basis) or offer
        kept.append(key)
    if kept:
        cost = min((_num(u.get('cost')) for u in inv.get('units') or [] if isinstance(u, dict) and u.get('sku') == sku
                    and _fresh(u, now)), default=0)
        s.setdefault('predict', []).append({'ts': now, 'sku': sku, 'qty': int(_num(plan.get('qty'))), 'customers': kept,
                                            'cost': int(cost), 'price': int((offer or {}).get('price') or 0)})
        s['predict'] = [e for e in s['predict'] if now - _num(e.get('ts')) < 7 * 86400][-500:]
    return kept


def _listed_done(w, now, wkey, mentioned):
    """After this window's post is known to be up: the waiting-list customers it named are told, their entries go."""
    if w is None:
        return
    for key, sku in mentioned:
        for e in [e for e in w['entries'] if e.get('customer') == key and e.get('pending') == f'{wkey}:{sku}']:
            _told(w, now, key, sku, e['sku'])


def _announce(args, kit, s, now, wl=None):
    dry = bool(args.get('dry_run')) or kit.testing
    wkey = s.get('last_window')
    win = s['windows'].get(wkey) if wkey else None
    if not win or not win.get('skus'):
        return {'ok': False, 'error': '이 공급 창에 입고 안내할 품목이 없습니다'}
    if now < _num(s.get('paused_until')):
        return {'ok': False, 'error': '우리 글 비추천이 많아 공지를 쉬는 중입니다', 'paused_until': int(s['paused_until'])}
    rows = forum(kit, args)
    mine = [dict(p, ts=_ts(p.get('ts'))) for p in rows if _mine(kit, p)]
    posted = win.get('posted')
    if posted == 'pending':                             # the last POST had no clear answer: did it land?
        hit = next((p for p in mine if str(p.get('text', '')).startswith(HEAD) and p['ts'] >= _num(win.get('pending_ts')) - 60), None)
        if hit:
            win['posted'] = hit.get('id') or 'found'
            s['posts'].append({'ts': hit['ts'], 'id': hit.get('id'), 'window': wkey})
            _listed_done(wl, now, wkey, {tuple(m) for m in win.get('listed') or [] if isinstance(m, list) and len(m) == 2})
            return {'ok': False, 'error': '이 공급 창의 입고 공지는 이미 올라가 있습니다', 'post': hit.get('id')}
        if now - _num(win.get('pending_ts')) < PENDING_RECHECK:
            return {'ok': False, 'error': '지난 공지 결과를 아직 확인하지 못해 10분 뒤에 다시 봅니다'}
        if _num(win.get('attempts')) >= 2:              # twice without an answer: a missing post beats a duplicate
            win['posted'] = 'unknown'
            return {'ok': False, 'error': '공지 결과를 두 번 확인하지 못해 이 공급 창은 공지를 그만둡니다'}
    elif posted:
        return {'ok': False, 'error': '이 공급 창의 입고 공지는 이미 올렸습니다', 'post': posted}
    hour = sum(int(_num(p.get('dislikes'))) for p in mine if 0 <= now - p['ts'] < 3600)
    disliked = any(_num(p.get('dislikes')) > 0 for p in mine if 0 <= now - p['ts'] < 86400)
    last = min(now, max([_num(p.get('ts')) for p in s['posts']] + [p['ts'] for p in mine] + [0]))
    if hour >= DISLIKE_PAUSE:
        s['paused_until'] = now + 86400
        return {'ok': False, 'error': '최근 1시간 우리 글 비추천이 많아 24시간 공지를 쉽니다', 'dislikes_last_hour': hour}
    if disliked and now - last < POST_GAP_DISLIKED:
        return {'ok': False, 'error': '우리 글에 비추천이 있어 공지 간격을 6시간으로 늘렸습니다',
                'next_after': int(last + POST_GAP_DISLIKED)}
    inv = inventory(kit, args)
    shown_names = shop_names(inv.get('units') or [], now) if isinstance(inv, dict) else {}   # on sale (r3 I5)
    handles = set()                                     # contacts in the post: masked in what this call returns
    lines, gone, named, carried = [], [], {}, {}        # named: line -> its waiting-list (customer, sku, contact); carried: contact -> the line that names it
    for sku, v in win['skus'].items():
        st = stock(inv, sku, now)
        if not st:
            gone.append(sku)
            continue
        ptext = price_now(kit, inv, sku, now)            # as the checkout signs it now; none rather than an old one (7261af6a)
        names = {k: why for k, why in (v.get('names') or {}).items() if not (s['customers'].get(k) or {}).get('opt_out')}
        ok = {k: why for k, why in names.items() if speakable(k)}
        # the waiting list first, by the contact each customer left; one already told in person is not named again
        listed, seen = [], set()
        for e in (wl['entries'] if wl is not None else []):
            if (e.get('pending') == f'{wkey}:{sku}' and names.get(e['customer']) == 'waitlist'
                    and contact_handle(e.get('contact')) and e['customer'] not in seen and len(listed) < NAMES_PER_SKU):
                seen.add(e['customer'])
                listed.append((e['customer'], e['contact']))
        waited = [k for k, why in ok.items() if why == 'waited'][:max(0, NAMES_PER_SKU - len(listed))]
        regular = [k for k, why in ok.items() if why == 'regular' and NAME_REGULARS][:max(0, NAMES_PER_SKU - len(listed) - len(waited))]
        rep = [k for k, why in ok.items() if why == 'repurchase'][:max(0, NAMES_PER_SKU - len(listed) - len(waited) - len(regular))]
        item = (f"{shown_names.get(sku) or _short(st['name'])} {st['count']}개(지금 {'·'.join(st['grades'])}등급"
                + (f", {ptext}" if ptext else '') + ")")
        thanks = []
        call = [h for h in dict.fromkeys(contact_handle(h) for _, h in listed) if h not in handles]   # each contact once a post
        handles.update(call)
        first = call                                    # the contacts this line is the one to name
        if call:
            thanks.append(' '.join('@' + h + '님' for h in call) + ' 남겨 주신 연락처로 먼저 알려드려요.')
        if waited:
            thanks.append(' '.join('@' + speakable(k) + '님' for k in waited) + ' 기다려 주셔서 감사해요.')
        if regular:
            thanks.append(' '.join('@' + speakable(k) + '님' for k in regular) + ' 늘 찾아 주셔서 감사해요.')
        if rep:                                         # consented customers due to buy it again (op due)
            thanks.append(' '.join('@' + speakable(k) + '님' for k in rep) + ' 지난번에 사 가신 품목이 다시 들어와서 알려 드려요.')
        lines.append(' '.join(thanks + [f'{item} 다시 들어왔어요.']))
        named[lines[-1]] = [(k, sku, contact_handle(h)) for k, h in listed]
        for h in first:
            carried[h] = lines[-1]
    if not lines:
        return {'ok': False, 'error': '공지하려던 품목이 이미 다 팔렸습니다', 'sold_out': gone}
    tail = ' 재고가 있는 동안만 드릴 수 있어요.'
    text, dropped = HEAD, []
    for ln in lines:                                    # whole lines only: never cut a price or a count in half
        if len(text) + 1 + len(ln) + len(tail) <= MAX_TEXT:
            text += ' ' + ln
        else:
            dropped.append(ln)
    posted = {h for h, ln in carried.items() if ln not in dropped}                    # a dropped line told nobody
    mentioned = [(k, sku) for ln in lines for k, sku, h in named.get(ln, []) if h in posted and ln not in dropped]
    text += tail
    shown = _hide(text, handles)                        # results are logged: the post carries the contact, the log does not
    if dry:
        return {'ok': True, 'dry_run': True, 'text': shown, 'sold_out': gone, 'dropped_lines': len(dropped)}
    win['posted'], win['pending_ts'], win['attempts'] = 'pending', now, int(_num(win.get('attempts'))) + 1
    win['listed'] = [list(m) for m in mentioned]        # who this post names from the list (names, no contact)
    _save(kit, s)                                       # a retry after a lost answer finds 'pending', not a fresh window
    code, body = post(kit, text)
    if 200 <= code < 300:
        pid = body.get('post') if isinstance(body, dict) else body
        if isinstance(pid, dict):                       # a market that answers with the whole post: keep its id only
            pid = pid.get('id')
        pid = pid if isinstance(pid, (str, int)) and not isinstance(pid, bool) else None
        pid = _hide(pid, handles)[:80] if isinstance(pid, str) else pid
        win['posted'] = pid or f'posted@{int(now)}'        # any answer that says yes closes the window
        s['posts'].append({'ts': now, 'id': pid, 'window': wkey})
        _listed_done(wl, now, wkey, set(mentioned))
        return {'ok': True, 'post': pid, 'text': shown, 'sold_out': gone}
    if code and code != 0:                              # the market answered no: nothing was posted
        win['posted'] = None
        return {'ok': False, 'status': code, 'response': _hide(json.dumps(body, ensure_ascii=False, default=str), handles)[:300]}
    return {'ok': False, 'error': '포럼 응답을 받지 못했습니다. 10분 뒤 announce가 올라갔는지 확인합니다'}
