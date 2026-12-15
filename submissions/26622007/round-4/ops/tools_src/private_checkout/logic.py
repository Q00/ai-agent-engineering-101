"""private_checkout - a sealed (private) checkout for one unit we really hold, and the settle that follows it.

op create {unit, price?, task, warranty_hours, claim, order?, endgame?, inquiry_task?, buyer?, resend?}
  W-20261201-1250 (대표님 12/1 12:54: the model decides, the shop gives it the facts): for an inquiry with checkouts of
  the same SKU from the last 15 min the answer carries payment_info: each one's order, unit, price, age_s, digest_hex,
  paid (money with that digest came in: chain, unsettled row, or the ledger's paid_unsettled line) with its tx_hash,
  settle_pending, resendable; the buyer's (the name the A2A message claims, set by the wrapper) open market orders since
  the first one; chain_read / market_read. The one hard rule: no new checkout for a unit whose earlier checkout's digest
  already has money in (code already_paid, the facts with it). resend: true hands back the last checkout (the same
  bytes: its iat is kept) while it can be (same unit and terms, RESEND_SPAN), else code resend_unavailable.
  resend-1202: resend without unit takes the unit, claim and warranty_hours not given (or null) from this inquiry's
  latest checkout (none: resend_unavailable reason no_earlier_checkout; r5 M1: two SKUs with one in the window, live
  or dead: reason ambiguous, pass the unit; r5 I1: the latest is dead (refused, unsettled, delivery_overdue ...):
  reason dead, its unit sold or expired: reason sold; never an earlier one), then the resend above as for any create.
op status {unit?, inquiry_task, buyer?}
  W-20261201-1250: payment_info of the inquiry's checkouts (of the unit's SKU, or of every SKU), nothing signed.
  owner-1555 (12/1 15:14 강원영-9994): a customer often comes back in a new A2A task; the issued row keeps the name the
  message claims (buyer), and payment_info (status and create) also takes that buyer's checkouts from other tasks
  (same_inquiry false; never resendable: the wrapper binds a digest to its task). Facts only: the one hard rule is the
  same rule (a paid unit gets no new checkout), now seeing that customer's other tasks too.
  Before signing: the unit is in our inventory now (GET /api/inventory), not promised to another inquiry's open checkout
  (an open checkout issued for the same inquiry - the same customer - does not block that customer's reissue; the
  inquiry is inquiry_task, set only by the A2A wrapper from the live message's task; without it nothing is spared),
  its grade now equals the claimed grade and the grade on its certificate, the inventory's wallet and the market's
  registered key for our shop are both the shop wallet that signs (kit role 'shop'), and the price is at least the
  goal (3) floor. Logs the checkout (with sha256 of the JWT, the data a buyer's payment must carry, and the holder) to
  logs/checkouts.jsonl. For a food unit whose market-signed certificate has grade null, the answer also carries
  grade_evidence (that certificate's unit, supplied_at, expires_at and our claim); the signed checkout is unchanged.
  When another inquiry holds the unit and no same-SKU/grade unit fits the price, answers
  code 'unit_held' with the same SKU's free units and their floors (cheapest first) so the offer can move to one.
op settle {order, checkout_jwt, checkout_mandate, payment_mandate}
  Only for a checkout we issued. Reads the unit again; forwards to /api/settle. On success appends the receipt to
  logs/sales.jsonl. When the buyer has paid us on chain but the market refuses the settle (the unit went, the order
  expired, ...), logs an 'unsettled' line so refund_check_order can refund that payment.
Clearance (떨이, 대표님 11/26 19:05): a food unit whose time left is half or less of min(its shelf life, 48 h) is on
clearance (shared clearance block): create without price issues its clearance price, and the floor for it drops with
the time left (below cost in the last quarter; never below 420, more than the sale fee). The answer carries clearance;
a clearance price never becomes the shown price of its SKU and grade. Water is never on clearance.
Cash-out (11/27): a cash-out quote (by 'cashout', see quote_floor) lowers the floor of the units of its SKU and grade
with CASH_HOURS or less left (unit_cash) to the market median it was set at, under cost (goal (2) gives way for these,
as for clearance). A longer-dated unit keeps its floor; asked under it, create names the short units (cashout_unit).
Shown price (operator 11/26 12:40): one price per SKU and grade lives in logs/quotes.json (the shared quote block,
also in check_item_inventory and restock_shoutout). create without price uses it; the first price a create uses
for an SKU and grade becomes it when there is none; a different agreed price is still issued (no refusal) and the
answer carries quote so the next offer uses the shown price.
No wallet transfer here: the buyer pays, the kit only signs the checkout.
"""
import base64
import fcntl
import hashlib
import json
import math
import os
import threading
import time
import urllib.error
import urllib.request

BASE = 'https://market.ourolabs.ai'
RPC = 'https://rpc-testnet.maroo.io'
GAS, FEE = 205, 210          # goal (3): floor = (cost + 205/qty + 210) / 0.99; one unit is the conservative qty
# 11/30 19:18 (대표님 #14522 "좀 남기자"): a normal sale keeps a profit on top of cost + gas + fee:
# max(PROFIT_MIN, PROFIT_RATE x cost). Floor = (cost + gas + fee + that) / 0.99; break-even (cash-out trigger) is without it.
PROFIT_MIN, PROFIT_RATE = 300, 0.10   # 20:4x (owner-1130 margin-2040): 8% -> 10%
DUP_SPAN = 30                # s: a second unit of a SKU and grade for one inquiry in this span is flagged (대표님 11/27)
DEAD = ('refused', 'unsettled', 'delivery_waived', 'delivery_overdue', 'replaced')
HOLD = 300                   # an open checkout keeps its unit for 5 minutes (대표님 06:2x: 15 min lost deals)
REISSUE_SPAN = 900           # one inquiry's back-to-back reissues of a unit stop sparing it its own hold after 15 min
MAX_WARRANTY = 72
LOG = 'logs/checkouts.jsonl'
# pending-1540 (12/02 15:16 장정열-59c6): restock_shoutout notice told the customer "단골가 B등급 3,370" for 실큰두부 and the
# same reply carried a checkout for another unit of it at 3,550 (paid at 3,550). A regular price the shop named to this
# buyer (logs/regular-offers.jsonl, written by that notice) for this SKU and grade within OFFER_TTL is the price signed
# when the asked or shown price is higher; it was worked out above that unit's floor, so another unit is used only
# when its own floor allows it. Not a new block: nothing is refused for it.
OFFERS = 'logs/regular-offers.jsonl'
OFFER_TTL = 2 * 3600
CONTACT_BOOK = 'logs/contact-book.json'
REGULAR_DISCOUNT = 0.03      # 12/05 profitmax: 3% automatic loyal regular discount (floored at unit profit floor, never clobbers quotes.json)
REGULAR_MIN_BUYS = 2         # verified exclusive settled orders in contact-book.json
# W-20261201-1250 (12/1 12:18:50 김경열-9143 62e52c37, 2,159): the customer paid the checkout (tx mined 12:19:13, its
# market order o-b62d9cd8a3b3 open since 12:19:12), said "Maroo에서 오류" at 12:19:21, and a -2 checkout for the same unit
# went out at 12:19:34; the customer paid that too and the first payment had to be refunded. 대표님 12:54: the model
# decides with the facts (payment_info, op status); the shop refuses only a new checkout for a unit already paid with an
# earlier checkout's digest (already_paid). An unreadable chain or market is told, not a refusal.
PAY_SCAN_MAX = 600           # blocks (about one a second) read back from the head
LEDGER_BUDGET = 10           # s: the market ledger read before a reissue (r2 M4)
PAY_SCAN_BUDGET = 15         # s for the whole chain read (live 12/1: 60 s back 2.0 s, 300 s 5.9 s, 600 s 13 s)
PAY_SCAN_WINDOW = 420        # s: the chain is read back this far at most (a payment comes seconds after its market
                             # order and an order lives 600 s: older ones are the open-order check's)
RESEND_SPAN = 120            # s: an earlier checkout handed back again only with 3 of its 5 min of hold left (r1 M5)
PAID_TEXT = ('이 단위는 이 손님에게 앞서 낸 결제서({order})로 이미 결제가 들어왔습니다. 같은 단위의 새 결제서는 내지 않습니다. '
             '손님께 결제를 확인하고 있다고 답하고, 이미 보낸 결제가 체인에 있으면 다시 결제하지 마시라고 안내합니다')
RESEND_TEXT = ('앞 결제서를 그대로 다시 보낼 수 없습니다(없거나, 다른 단위·가격·조건이거나, 낸 지 2분이 지났습니다). '
               'payment_info를 보고 정하고, 새로 내려면 resend 없이 다시 호출합니다')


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


def _quotes_path(kit):
    return 'logs/quotes.test.json' if kit.testing else QUOTES


def _p(kit, path):
    """Test runs (forge) use logs/*.test.jsonl so a test never touches the real records."""
    return path.replace('.jsonl', '.test.jsonl') if kit.testing else path


def _http(kit, method, path, body=None, auth=True, timeout=None):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers=dict({'content-type': 'application/json'},
                                              **({'authorization': 'Bearer ' + kit.token('shop')} if auth else {})))
    try:
        with urllib.request.urlopen(req, timeout=timeout or (40 if method == 'POST' else 8)) as r:
            return r.status, json.loads(r.read().decode() or 'null')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or 'null')
        except ValueError:
            return e.code, None
    except (urllib.error.URLError, OSError, ValueError):
        return 0, None


def _lines(path):
    try:
        with open(path, encoding='utf-8') as f:
            return [x for x in (json.loads(l) for l in f if l.strip().startswith('{')) if isinstance(x, dict)]
    except (OSError, ValueError):
        return []


def _refund_rows(path, own):
    """Optional before the first transfer; corrupt, inaccessible or semantically damaged is not empty.
    own: the refunds.jsonl journal (every row there is a refund and must name an order or a payment)."""
    try:
        f = open(path, encoding='utf-8')
    except FileNotFoundError:
        return []
    with f:
        rows = []
        for line in f:
            if line.strip():
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError('refund journal row must be an object')
                if (own or row.get('purpose') == 'refund') and not any(
                        isinstance(row.get(k), str) and row[k].strip() for k in ('order', 'paid_tx')):
                    raise ValueError('refund journal row names neither an order nor a payment')
                rows.append(row)
        return rows


def _is_refund(row, own):
    """A supply send is the only row that is not a refund; a damaged row (no or odd purpose) naming our order counts."""
    return own or row.get('purpose') != 'supply'


def _log(kit, line):
    with open(_p(kit, LOG), 'a', encoding='utf-8') as f:
        f.write(json.dumps(line, ensure_ascii=False, separators=(',', ':')) + '\n')


def _regular_buy_count(kit, args, buyer):
    """Verified exclusive settled purchase count for `buyer` in contact-book.json (same strict ownership check as customer_memory)."""
    if not isinstance(buyer, str) or not buyer.strip():
        return 0
    key = buyer.strip()
    if kit.testing:
        cb = args.get('_contact_book')
    else:
        try:
            with open(_p(kit, CONTACT_BOOK), 'r', encoding='utf-8', errors='replace') as f:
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


def regular_offer_for(kit, buyer, sku, grade, now):
    """The last regular price named to this buyer for this SKU and grade in OFFER_TTL ({ts, unit, price, ...}), or None."""
    if not isinstance(buyer, str) or not buyer:
        return None
    for r in reversed(_lines(_p(kit, OFFERS))):
        if not 0 <= now - (r.get('ts') or 0) < OFFER_TTL:
            continue
        if r.get('customer') == buyer[:60] and r.get('sku') == sku and str(r.get('grade')) == str(grade) \
                and type(r.get('price')) is int and r['price'] > 0:
            return r
    return None


def inventory(kit, args):
    if kit.testing:
        return args.get('_inventory') or {}
    st, body = _http(kit, 'GET', '/api/inventory')
    if st != 200 or not isinstance(body, dict):
        raise RuntimeError(f'inventory unreadable ({st})')
    return body


def registered_key(kit, args):
    if kit.testing:
        return args.get('_registered')
    st, body = _http(kit, 'GET', '/api/shops', auth=False)
    shops = (body or {}).get('shops') if isinstance(body, dict) else None
    me = next((s for s in shops or [] if isinstance(s, dict) and s.get('name') == kit.name), None)
    return (me or {}).get('pubkey')


def _shop_url(kit, args, timeout=5):
    if kit.testing:
        return args.get('_shop_url')
    st, body = _http(kit, 'GET', '/api/shops', auth=False, timeout=timeout)
    shops = (body or {}).get('shops') if isinstance(body, dict) else None
    me = next((s for s in shops or [] if isinstance(s, dict) and s.get('name') == kit.name), None)
    return me.get('url') if isinstance(me, dict) and isinstance(me.get('url'), str) else None


def sealed_settle(kit, args, order, timeout=8):
    """Our settle row for this order if the market already has it (a settle whose answer was lost)."""
    if kit.testing:
        by = args.get('_sealed_settles')
        if isinstance(by, dict):
            return by.get(order)
        return args.get('_sealed_settle')
    import urllib.parse
    st, rows = _http(kit, 'GET', '/api/ledger/sealed?order=' + urllib.parse.quote(order), timeout=timeout)
    if st == 200 and isinstance(rows, list):
        return next((dict(r.get('data') or {}, seq=r.get('seq')) for r in rows if r.get('kind') == 'settle'), None)
    if st in (403, 404):
        return None
    raise RuntimeError(f'sealed ledger unreadable ({st})')


def _record_sale(kit, rec, ledger, base):
    sale = {k: rec.get(k) for k in ('order', 'amount', 'shop_fee', 'tx_hash', 'warranty_hours')}
    sale.update(ts=int(time.time()), ledger=ledger)
    path = _p(kit, 'logs/sales.jsonl')
    with open(path, 'a', encoding='utf-8') as f:
        # Serialize settlement writers here; a legacy sale prevents another count, not a verified binding.
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        if not any(str(s.get('order')) == base['order'] for s in _lines(path)):
            f.write(json.dumps(sale, separators=(',', ':')) + '\n')
            f.flush()
        if not any(_settlement_bound(row)
                   and str(row.get('order')) == base['order']
                   and row['digest_hex'] == base['digest_hex']
                   and _n(row.get('tx_hash')) == _n(base['tx_hash'])
                   for row in _lines(_p(kit, LOG))):
            _log(kit, dict(base, event='settled', ledger=ledger))
    return sale


def settle_call(kit, args, body):
    if kit.testing:
        return args.get('_settle') or (0, None)
    return _http(kit, 'POST', '/api/settle', body)


def cert_grade(cert):
    if isinstance(cert, dict):
        for k in ('grade', 'claim'):
            if cert.get(k) in ('A', 'B', 'C'):
                return cert[k]
        inner = cert.get('cert') or cert.get('data')
        if isinstance(inner, dict):
            return cert_grade(inner)
    return None


def paid_us(kit, args, tx_hash, hx):
    """The buyer's transfer really came to our shop wallet with this checkout's digest as its data (mined, ok).
    Without this a buyer could name someone else's payment and hold that refund for a person to check."""
    if kit.testing:
        return None if args.get('_tx_down') else not args.get('_tx_bad')
    if not isinstance(tx_hash, str) or len(tx_hash) != 66 or not tx_hash.startswith('0x'):
        return False
    try:
        def call(m, p):
            req = urllib.request.Request(RPC, data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': m, 'params': p}).encode(),
                                         headers={'content-type': 'application/json', 'user-agent': 'ax-shop/1.0'})
            with urllib.request.urlopen(req, timeout=10) as r:
                return json.loads(r.read().decode()).get('result')
        tx, rc = call('eth_getTransactionByHash', [tx_hash]), call('eth_getTransactionReceipt', [tx_hash])
    except Exception:
        return None                                  # chain not reachable: not a no, ask again later
    return isinstance(tx, dict) and isinstance(rc, dict) and rc.get('status') == '0x1' \
        and str(tx.get('to') or '').lower() == kit.address('shop').lower() \
        and str(tx.get('input') or '').lower().removeprefix('0x') == hx.lower()


def _cost(v):
    """A unit's cost as a number, 0 for anything odd: another unit's bad cost never stops this checkout."""
    try:
        f = float(v) if not isinstance(v, bool) else 0.0
        return f if math.isfinite(f) and 0 <= f < 1e12 else 0.0
    except (TypeError, ValueError):
        return 0.0


def profit(cost):
    return max(PROFIT_MIN, math.ceil(max(cost, 0) * PROFIT_RATE))


def even_price(cost):
    """Break-even: cost + gas + fee, no profit (where a price is 'under cost')."""
    return math.ceil((cost + GAS + FEE) / 0.99)


def floor_price(cost, endgame, unit=None, now=None):
    if endgame:
        return math.ceil((GAS + FEE) / 0.99)
    food = math.ceil((cost + GAS + FEE + profit(cost)) / 0.99)
    g = goods_floor(unit, now)                       # owner-1202 nonfood3: goods keep the goal (3) floor when higher
    return food if g is None else max(food, g)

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


def unit_floor(x, endgame, now, base=None, cash=None):
    """The lowest price for this unit: the goal (3) floor (or the endgame floor), or its clearance floor or its cash-out
    floor (cash, unit_cash: only a unit with CASH_HOURS or less left) when lower."""
    low = floor_price(_cost(x.get('cost')), endgame, x, now)
    if cash is not None:
        low = min(low, cash)
    try:                                             # the clearance note is extra: a bad unit field never stops a checkout
        cl = clearance(x, base, now)
    except Exception:
        cl = None
    return min(low, cl['floor']) if cl else low


def _short(x, now):
    h = _hours_left(x, now)
    return h is not None and h < GOOD_MIN


def _on_clear(x, base, now):
    try:
        return clearance(x, base, now) is not None
    except Exception:
        return True                                  # unsure: not a stand-in unit


def _settlement_bound(r):
    return (r.get('event') == 'settled' and r.get('settlement_bound') is True
            and bool(r.get('digest_hex')) and bool(_n(r.get('tx_hash'))))


def _last_price(rows, holder, sku, grade, now):
    """owner-0910 D2: {'price', 'order'} of this inquiry's latest checkout for the SKU and grade issued in the last
    REISSUE_SPAN seconds and not settled; None when there is none."""
    paid = {r.get('digest_hex') for r in rows if _settlement_bound(r) or r.get('event') in ('delivery_waived', 'delivery_overdue')
            or (r.get('event') == 'delivery_bound' and r.get('can_attach_at_issue_return') is False)}   # r1 M3: not seen
    for r in reversed(rows):
        if r.get('event') == 'issued' and r.get('holder') == holder and r.get('sku') == sku and r.get('grade') == grade \
                and 0 <= now - (r.get('ts') or 0) < REISSUE_SPAN and r.get('digest_hex') not in paid \
                and type(r.get('price')) is int and r['price'] > 0:
            return {'price': r['price'], 'order': str(r.get('order'))}
    return None


def _prior_checkouts(rows, holder, sku, now, inv=None, buyer=None):
    """W-20261201-1250: this inquiry's checkouts for the SKU issued in the last REISSUE_SPAN seconds that the customer
    may have paid and that did not sell: their unit is still in our inventory (inv; r1 I2: a sold unit leaves it, and
    the sealed sales buyers settle with the market write no 'settled' row here), not settled, not dropped from their
    reply (delivery_waived, or bound when the inquiry could no longer take it). Oldest first. owner-1555: with buyer
    (the claimed name), that customer's checkouts from other inquiries (tasks) too."""
    gone = {r.get('digest_hex') for r in rows if _settlement_bound(r) or r.get('event') == 'delivery_waived'
            or (r.get('event') == 'delivery_bound' and r.get('can_attach_at_issue_return') is False)}
    buyer = buyer if isinstance(buyer, str) and buyer else None
    return [r for r in rows if r.get('event') == 'issued' and holder
            and (r.get('holder') == holder or (buyer is not None and r.get('buyer') == buyer))
            and r.get('sku') == sku and r.get('digest_hex') and r.get('digest_hex') not in gone
            and type(r.get('ts')) in (int, float) and 0 <= now - r['ts'] < REISSUE_SPAN
            and (inv is None or unit_now(inv, r.get('unit')))]


def _undelivered_digests(rows):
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
    return {d for d in failed if not live_binds.get(d)}


def _effective_dead(rows):
    """Digests closed by terminal events; a 'replaced' row counts only if its replaced_by checkout was not dropped/undelivered (I1)."""
    undeliv = _undelivered_digests(rows)
    dead = set(undeliv)
    for r in rows:
        ev, d = r.get('event'), r.get('digest_hex')
        if not d:
            continue
        if ev == 'replaced':
            rb = r.get('replaced_by_digest') or r.get('replaced_by')
            if not rb or rb not in undeliv:
                dead.add(d)
        elif _settlement_bound(r) or ev in DEAD:
            dead.add(d)
    return dead


def _open_other_sku_checkouts(rows, holder, sku, inv, now, sealed_digests=()):
    """W-20261205-0905: live, unsettled checkouts of OTHER SKUs issued in this same inquiry (holder) within HOLD
    seconds whose units are still in our live inventory. A sold unit leaves inv (or appears sealed in sales.jsonl, I2),
    so it immediately stops blocking. Oldest first."""
    if not holder or not sku:
        return []
    dead = _effective_dead(rows) | set(sealed_digests or ())
    return [r for r in rows if r.get('event') == 'issued' and r.get('holder') == holder
            and r.get('sku') and r.get('sku') != sku and r.get('digest_hex')
            and r.get('digest_hex') not in dead
            and type(r.get('ts')) in (int, float) and 0 <= now - r['ts'] < HOLD
            and unit_now(inv, r.get('unit'))]


_UNSET = object()


def _paid_confirmed(c):
    """survey-fix-1208 P1: an earlier checkout whose money came in with a transfer we tie to it (paid with a tx_hash),
    not unattributed and with nothing owed back (refund_owed: the market refused that settle). Its settle may still be
    pending; it no longer holds the customer's payment slot, so it does not block another SKU's checkout."""
    return (isinstance(c, dict) and c.get('paid') is True and bool(_n(c.get('tx_hash')))
            and bool(c.get('digest_hex')) and not c.get('payment_unattributed')
            and not c.get('refund_owed') and not c.get('refund_tx_hashes'))


def _check_open_others_payment(kit, no_buyer_args, rows, open_others, now, *, inv=_UNSET, allow_paid=False,
                               left=None):
    """Verify on-chain + local payment state of open_others; returns (refusal_dict_or_None, other_info, open_checkout).
    survey-fix-1208 P1 (12/07 03:11 쌀 결제 뒤 김치 5,870 이탈): with allow_paid, an earlier checkout that is paid with a
    confirmed tx (_paid_confirmed) stops blocking even while its settle is pending; the rest are checked as before and,
    when nothing is left, (None, other_info, None). left (a list) gets the still-open rows. The pre-sign recheck of a
    replacement keeps allow_paid False: a checkout paid in the meantime is never replaced."""
    other_info = _call_payment_info(kit, no_buyer_args, rows, open_others, now, inv=inv)
    if allow_paid:
        done = {str(c['digest_hex']) for c in other_info['checkouts'] if _paid_confirmed(c)}
        open_others = [r for r in open_others if str(r.get('digest_hex') or '') not in done]
        if not open_others:
            if isinstance(left, list):
                left[:] = []
            return (None, other_info, None)
        rest = {str(r.get('digest_hex') or '') for r in open_others}
        other_info = dict(other_info, checkouts=[c for c in other_info['checkouts']
                                                 if str(c.get('digest_hex') or '') in rest or not c.get('digest_hex')])
    if isinstance(left, list):
        left[:] = open_others
    latest = open_others[-1]
    open_checkout = {
        'order': str(latest.get('order') or ''),
        'sku': str(latest.get('sku') or ''),
        'unit': str(latest.get('unit') or ''),
        'grade': latest.get('grade'),
        'price': latest.get('price'),
        'age_s': max(0, int(now - latest['ts'])),
        'expires_in_s': max(0, int(latest['ts'] + HOLD - now)),
    }
    paid_other = next((c for c in other_info['checkouts']
                       if c.get('paid') or c.get('settle_pending')), None)
    if paid_other is not None:
        src = next((r for r in open_others if r.get('digest_hex') == paid_other.get('digest_hex')), latest)
        paid_oc = {
            'order': str(paid_other.get('order') or src.get('order') or ''),
            'sku': str(src.get('sku') or ''),
            'unit': str(paid_other.get('unit') or src.get('unit') or ''),
            'grade': src.get('grade'),
            'price': paid_other.get('price') if paid_other.get('price') is not None else src.get('price'),
            'age_s': paid_other.get('age_s') if paid_other.get('age_s') is not None else max(0, int(now - src['ts'])),
            'expires_in_s': max(0, int(src['ts'] + HOLD - now)),
        }
        return ({
            'ok': False, 'code': 'unpaid_checkout_open', 'paid': True,
            'tx_hash': paid_other.get('tx_hash'),
            'open_checkout': paid_oc,
            'payment_info': other_info,
            'error': ('같은 대화의 앞선 다른 품목 결제서에 이미 결제가 들어와 있거나 정산 진행 중입니다. '
                      '새 결제서를 발급하거나 교체하지 않았습니다. 손님께 다시 결제하지 마시라고 안내하고 정산 완료 후 진행하세요'),
        }, other_info, open_checkout)
    unattr_other = next((c for c in other_info['checkouts'] if c.get('payment_unattributed')), None)
    if unattr_other is not None:
        src = next((r for r in open_others if r.get('digest_hex') == unattr_other.get('digest_hex')), latest)
        unattr_oc = {
            'order': str(unattr_other.get('order') or src.get('order') or ''),
            'sku': str(src.get('sku') or ''),
            'unit': str(unattr_other.get('unit') or src.get('unit') or ''),
            'grade': src.get('grade'),
            'price': unattr_other.get('price') if unattr_other.get('price') is not None else src.get('price'),
            'age_s': unattr_other.get('age_s') if unattr_other.get('age_s') is not None else max(0, int(now - src['ts'])),
            'expires_in_s': max(0, int(src['ts'] + HOLD - now)),
        }
        return ({
            'ok': False, 'code': 'unpaid_checkout_open',
            'payment_unattributed': True,
            'open_checkout': unattr_oc,
            'payment_info': other_info,
            'error': ('같은 대화의 앞선 다른 품목 결제서에 귀속 확인이 필요한 입금 기록이 있어 '
                      '새 결제서를 발급하거나 교체하지 않았습니다. 입금·정산 여부를 확인한 뒤 다시 진행하세요'),
        }, other_info, open_checkout)
    if other_info.get('chain_read') != 'ok':
        return ({
            'ok': False, 'code': 'unpaid_checkout_open',
            'chain_read': other_info.get('chain_read'),
            'open_checkout': open_checkout,
            'payment_info': other_info,
            'error': ('앞선 다른 품목 결제서의 체인 결제 여부를 지금 확인할 수 없어 새 결제서를 발급하거나 교체하지 않았습니다. '
                      '결제 여부를 확인한 뒤 다시 진행하세요'),
        }, other_info, open_checkout)
    return (None, other_info, open_checkout)


def _last_own(rows, holder, inv, now, unit_id='', sku=None):
    """resend-1202: this inquiry's (holder only, never another task's) latest issued checkout of each SKU in the last
    REISSUE_SPAN, taken with no stock or settle filter (r5 I1: _prior_checkouts drops a sold unit's row, so its p[-1]
    could be an EARLIER checkout under a sold latest, the W-20261201-1250 double sale). r5 M1: (None, 'ambiguous') when
    more than one SKU has one (live or dead: which one is not guessed). For the one SKU: (row, None) when that latest is
    usable; (None, 'dead') when it is DEAD or dropped from its reply (settled, refused, unsettled, delivery_waived or
    _overdue, bound too late); (None, 'sold') when its unit left our inventory (sold or expired). An earlier checkout is
    never taken. (None, 'no_earlier_checkout') when there is none."""
    dead = _effective_dead(rows)
    own = [r for r in rows if r.get('event') == 'issued' and holder and r.get('holder') == holder
           and r.get('digest_hex') and type(r.get('ts')) in (int, float) and 0 <= now - r['ts'] < REISSUE_SPAN]
    if unit_id:
        unit = unit_now(inv, unit_id)
        asked_sku = (unit or {}).get('sku') or next((r.get('sku') for r in reversed(own) if r.get('unit') == unit_id), None)
        if not asked_sku:
            return None, 'no_earlier_checkout'
        own = [r for r in own if r.get('sku') == asked_sku]
    if sku is not None:
        own = [r for r in own if r.get('sku') == sku]
    lasts = {r.get('sku'): r for r in own}            # oldest first: the last one written wins
    if len(lasts) > 1:
        return None, 'ambiguous'
    if not lasts:
        return None, 'no_earlier_checkout'
    last = next(iter(lasts.values()))
    if last.get('digest_hex') in dead:
        return None, 'dead'
    if not unit_now(inv, last.get('unit')):
        return None, 'sold'
    return last, None


def _open_orders(ledger, buyer, t0, now):
    """The buyer's market orders made since t0 (5 s slack) that are not expired and not settled (facts for the model:
    orders name no shop, so one may be another shop's)."""
    done = {str((r.get('data') or {}).get('order')) for r in ledger if isinstance(r, dict) and r.get('kind') == 'settle'}
    out = []
    for r in ledger:
        dt = r.get('data') if isinstance(r, dict) else None
        if r.get('kind') != 'order' or not isinstance(dt, dict) or dt.get('buyer') != buyer:
            continue
        ts, exp = r.get('ts'), dt.get('expires')
        if type(ts) in (int, float) and type(exp) in (int, float) and ts >= t0 - 5 and exp > now \
                and str(dt.get('order')) not in done:
            out.append({'order': str(dt.get('order')), 'expires': int(exp), 'ts': ts})
    return out


def _rpc(calls, timeout=10):
    """JSON-RPC batch to the chain: results in the order of calls (an error raises)."""
    body = [{'jsonrpc': '2.0', 'id': i, 'method': m, 'params': p} for i, (m, p) in enumerate(calls)]
    req = urllib.request.Request(RPC, data=json.dumps(body).encode(),
                                 headers={'content-type': 'application/json', 'user-agent': 'ax-shop/1.0'})
    if timeout <= 0:
        raise TimeoutError('payment scan out of time')
    with urllib.request.urlopen(req, timeout=min(10, timeout)) as r:
        got = json.loads(r.read().decode())
    by = {x.get('id'): x for x in got if isinstance(x, dict)} if isinstance(got, list) else {}
    if len(by) != len(calls) or any('result' not in by.get(i, {}) for i in range(len(calls))):
        raise RuntimeError('rpc batch incomplete')
    return [by[i]['result'] for i in range(len(calls))]


def chain_paid(kit, args, digests, t0, *, deadline=None):
    """[{tx, input}] of ok transfers to our shop wallet whose data is one of digests, in blocks from t0 (10 s slack) to
    the head. Raises when the chain cannot be read that far back."""
    if kit.testing:
        v = args.get('_chain_paid', [])
        if v is None:
            raise RuntimeError('chain down (test)')
        return [{'tx': x.get('tx'), 'input': x.get('input')} for x in v if x.get('ok') and x.get('input') in digests]
    me, cand = kit.address('shop').lower(), []
    t_end = time.monotonic() + PAY_SCAN_BUDGET if deadline is None else deadline

    def call(batch):
        # A socket timeout is idle time only; bound the entire RPC even on slow response bodies.
        return _deadline_read(t_end, lambda: _rpc(batch, t_end - time.monotonic()),
                              slot=_CHAIN_READ_SLOT, name='chain RPC')

    n = int(call([('eth_blockNumber', [])])[0], 16)
    read = 0
    while True:
        if read >= PAY_SCAN_MAX or n < 0:
            raise RuntimeError('payment scan did not reach the checkout')
        lo = max(0, n - 49)
        blocks = call([('eth_getBlockByNumber', [hex(b), True]) for b in range(lo, n + 1)])
        if any(not isinstance(b, dict) for b in blocks):
            raise RuntimeError('block not readable')
        for b in blocks:
            for tx in b.get('transactions') or []:
                if isinstance(tx, dict) and str(tx.get('to') or '').lower() == me \
                        and str(tx.get('input') or '').lower().removeprefix('0x') in digests:
                    cand.append(tx)
        read += n + 1 - lo
        n = lo - 1
        if min(int(b['timestamp'], 16) for b in blocks) < t0 - 10:
            break
    out = []
    for tx in cand:
        rc = call([('eth_getTransactionReceipt', [tx['hash']])])[0]
        if not isinstance(rc, dict) or rc.get('status') == '0x1':      # mined with no receipt yet: counted as paid
            out.append({'tx': tx['hash'], 'input': str(tx.get('input') or '').lower().removeprefix('0x')})
    return out


# urllib timeouts are per socket operation, not whole-response deadlines.
# Keep deadline-bound reads off the checkout thread, and cap stranded reads
# across calls if a network peer keeps a response open.
_LEDGER_READ_SLOT = threading.BoundedSemaphore(1)
_CHAIN_READ_SLOT = threading.BoundedSemaphore(1)


def _deadline_read(deadline, read, *, slot=_LEDGER_READ_SLOT, name='ledger read', wait=False):
    # wait (survey-fix-1208 P2): queue for the slot until the deadline instead of failing at once when another
    # inquiry's read holds it; still one read at a time and never past the deadline.
    if not (slot.acquire(timeout=max(0.0, deadline - time.monotonic())) if wait else slot.acquire(blocking=False)):
        raise RuntimeError(f'previous {name} still running')
    result, errors = [], []
    done = threading.Event()

    def work():
        try:
            result.append(read())
        except Exception as exc:
            errors.append(exc)
        finally:
            slot.release()
            done.set()

    try:
        if time.monotonic() >= deadline:
            raise RuntimeError(f'{name} out of time')
        threading.Thread(target=work, daemon=True).start()
    except BaseException:
        slot.release()
        raise
    if not done.wait(max(0, deadline - time.monotonic())) or time.monotonic() >= deadline:
        raise RuntimeError(f'{name} out of time')
    if errors:
        raise errors[0]
    return result[0]


def _partial_ledger(cache):
    rows = cache.get('rows_by_seq') or {}
    return [rows[k] for k in sorted(rows, key=lambda x: (x is None, x or 0))] if rows else None


def _market_tail_impl(kit, args, t0, now, budget=LEDGER_BUDGET, cache=None):
    """The market ledger's rows from before t0 to now. Raises when it cannot be read that far back."""
    if kit.testing:
        v = args.get('_ledger', [])
        if v is None:
            raise RuntimeError('ledger down (test)')
        return v
    if budget <= 0:
        raise RuntimeError('ledger read out of time')
    c = cache if isinstance(cache, dict) else {}
    rows = dict(c.get('rows_by_seq') or {})
    last_back = int(c.get('last_back') or 0)
    if rows:
        ts_vals = [float(r['ts']) for r in rows.values() if isinstance(r, dict) and type(r.get('ts')) in (int, float)]
        if ts_vals and min(ts_vals) <= t0 - 10:
            return [rows[k] for k in sorted(rows, key=lambda x: (x is None, x or 0))]
    t_end = time.monotonic() + budget
    for back in (500, 1000, 1500, 2000):            # ?after=-N: the 500 rows from N rows before the head
        if back <= last_back:
            continue
        left = t_end - time.monotonic()
        if left <= 0:
            raise RuntimeError('ledger read out of time')
        st, page = _deadline_read(t_end, lambda back=back, left=left:
                                  _http(kit, 'GET', f'/api/ledger?after=-{back}', auth=False, timeout=min(8, left)))
        if st != 200 or not isinstance(page, list) or not page or not all(isinstance(r, dict) for r in page):
            raise RuntimeError(f'ledger unreadable ({st})')
        if back == 500 and not float(page[-1].get('ts') or 0) >= now - 3600:
            raise RuntimeError('ledger tail is not recent')   # not the tail (a changed API): never read as no order
        for r in page:
            rows[r.get('seq')] = r
        last_back = back
        if isinstance(cache, dict):
            cache['rows_by_seq'] = rows
            cache['last_back'] = last_back
        if float(page[0].get('ts') or 0) <= t0 - 10:
            break
    else:
        raise RuntimeError('ledger tail does not reach the checkout')
    return [rows[k] for k in sorted(rows, key=lambda x: (x is None, x or 0))]


def market_tail(kit, args, t0, now, budget=LEDGER_BUDGET):
    return _market_tail_impl(kit, args, t0, now, budget=budget)


_DEFAULT_MARKET_TAIL = market_tail


def _fetch_market_tail(kit, args, t0, now, budget=LEDGER_BUDGET, cache=None):
    if market_tail is _DEFAULT_MARKET_TAIL:
        return _market_tail_impl(kit, args, t0, now, budget=budget, cache=cache)
    if budget == LEDGER_BUDGET:
        return market_tail(kit, args, t0, now)
    return market_tail(kit, args, t0, now, budget=budget)


SEALED_BUDGET = 5            # s: live settle check budget for paid checkouts not yet synced to sales.jsonl
SEALED_CHECK_MAX = 8         # max /api/ledger/sealed lookups per payment_info call


def _ledger_covered_ts(ledger, t0):
    ts_vals = [float(r['ts']) for r in (ledger or []) if isinstance(r, dict) and type(r.get('ts')) in (int, float)]
    return min(ts_vals) if ts_vals else float(t0)


def _ledger_settled(kit, args, prior, remember, settled_tx, sent_tx, paid_hashes, outstanding,
                    t0, now, ledger_cache=None):
    """Reconcile only outstanding transfers against the live market ledger. Never raises."""
    need = [r for r in prior if outstanding(str(r['digest_hex']), str(r.get('order')))]
    if not need:
        return
    t_end = time.monotonic() + SEALED_BUDGET
    seen_orders, checked = set(), 0
    checked_pairs = {}

    def match_settle(s, queried_order=None):
        if not isinstance(s, dict):
            return
        s_tx = _n(s.get('tx_hash'))
        s_order = str(s.get('order') or '')
        if not s_tx or (queried_order and s_order and s_order != queried_order):
            return                                     # order without a transfer never proves a digest
        s_order = s_order or queried_order or ''
        for r in need:
            d, o = str(r['digest_hex']), str(r.get('order') or '')
            if s_tx not in outstanding(d, o):
                continue
            matched = s_tx in paid_hashes.get(d, ())
            if not matched and s_order == o and s_tx in sent_tx.get((d, o), ()):
                # The buyer supplies a tx on a POST. Confirm its actual chain input independently.
                pair = (d, s_tx)
                if pair not in checked_pairs and time.monotonic() < t_end:
                    read = lambda d=d, s_tx=s_tx: paid_us(kit, args, s_tx, d)
                    try:
                        checked_pairs[pair] = (read() if kit.testing else _deadline_read(
                            t_end, read, slot=_CHAIN_READ_SLOT, name='chain RPC')) is True
                    except Exception:
                        checked_pairs[pair] = False
                matched = checked_pairs.get(pair, False)
            if matched:
                remember(d, s.get('tx_hash'), prefer=True)
                settled_tx.setdefault(d, set()).add(s_tx)

    def all_done():
        return not any(outstanding(str(r['digest_hex']), str(r.get('order'))) for r in need)

    def probe(cands):
        nonlocal checked
        for m_order in cands:
            if all_done() or checked >= SEALED_CHECK_MAX or not m_order or m_order in seen_orders:
                continue
            left = t_end - time.monotonic()
            if left <= 0:
                return
            seen_orders.add(m_order)
            checked += 1
            try:
                read = lambda m_order=m_order, left=left: sealed_settle(kit, args, m_order, timeout=min(4, left))
                match_settle(read() if kit.testing else _deadline_read(t_end, read, wait=True), m_order)
            except Exception:
                pass

    probe([str(r.get('order') or '') for r in need if sent_tx.get((str(r['digest_hex']), str(r.get('order'))))])
    if all_done() or checked >= SEALED_CHECK_MAX or time.monotonic() >= t_end:
        return
    cache = ledger_cache if isinstance(ledger_cache, dict) else {}
    if cache.get('fetched') and (
            cache.get('failed') or cache.get('rows') is None
            or cache.get('covered_ts', 1e18) <= t0 - 5
            or int(cache.get('last_back') or 0) >= 2000):
        ledger = cache.get('rows')
    else:
        left = t_end - time.monotonic()
        if left <= 0:
            return
        try:
            ledger = _fetch_market_tail(kit, args, t0, now, budget=min(LEDGER_BUDGET, left), cache=cache)
            cache.update(fetched=True, rows=ledger, covered_ts=_ledger_covered_ts(ledger, t0))
        except Exception:
            if cache.get('rows_by_seq'):
                ledger = _partial_ledger(cache)
                cache.update(fetched=True, failed=True, rows=ledger, covered_ts=_ledger_covered_ts(ledger, t0))
            else:
                cache.update(fetched=True, rows=None, covered_ts=t0)
                return
    if not isinstance(ledger, list):
        return
    sealed_rows = []
    order_buyer = {}
    for row in ledger:
        if not isinstance(row, dict):
            continue
        dt = row.get('data') if isinstance(row.get('data'), dict) else None
        if not dt:
            continue
        kind = row.get('kind')
        if kind == 'order' and dt.get('order') and isinstance(dt.get('buyer'), str):
            order_buyer[str(dt['order'])] = dt['buyer']
        elif kind == 'settle':
            r_ts = row.get('ts')
            if type(r_ts) in (int, float) and r_ts < t0 - 5:
                continue
            if dt.get('sealed'):
                if dt.get('order'):
                    sealed_rows.append((str(dt['order']), dt.get('shop')))
            else:
                match_settle(dt)
    if all_done() or not sealed_rows:
        return
    need_buyers = {r.get('buyer') for r in need if isinstance(r.get('buyer'), str) and r.get('buyer')}
    buyer_cands = [o for o, _ in reversed(sealed_rows) if order_buyer.get(o) in need_buyers]
    probe(buyer_cands)
    left = t_end - time.monotonic()
    if all_done() or checked >= SEALED_CHECK_MAX or left <= 0:
        return
    try:
        read = lambda left=left: _shop_url(kit, args, timeout=min(3, left))
        my_url = read() if kit.testing else _deadline_read(t_end, read)
    except Exception:
        my_url = None
    rest = [(o, shop) for o, shop in reversed(sealed_rows) if o not in seen_orders]
    if my_url:
        rest = [x for x in rest if x[1] == my_url] + [x for x in rest if x[1] != my_url]
    probe([o for o, _ in rest])

def _payment_scan(kit, args, prior, now, *, deadline=None):
    t0 = min(r['ts'] for r in prior)
    digests = {str(r['digest_hex']) for r in prior}
    try:
        return chain_paid(kit, args, digests, max(t0, now - PAY_SCAN_WINDOW), deadline=deadline), (
            'partial' if t0 < now - PAY_SCAN_WINDOW else 'ok')
    except Exception:
        return [], 'unavailable'


def payment_info(kit, args, rows, prior, now, *, chain_scan=None, ledger_cache=None, local_only=False, inv=_UNSET):
    """The facts on the inquiry's earlier checkouts (prior, oldest first) for the model (see op create). Never raises:
    a read that fails is told (chain_read / market_read 'unavailable')."""
    t0 = min(r['ts'] for r in prior)
    digests = {str(r['digest_hex']) for r in prior}
    # Consider issuance outside this reply's scope before accepting legacy order-only evidence.
    issued_by_order = {}
    for r in list(rows) + list(prior):
        if r.get('event') == 'issued' and r.get('order') and r.get('digest_hex'):
            issued_by_order.setdefault(str(r['order']), set()).add(str(r['digest_hex']))

    def attributed_digest(order, digest=None):
        issued = issued_by_order.get(str(order), set())
        if digest:
            return str(digest) if str(digest) in issued else None
        return next(iter(issued)) if len(issued) == 1 else None

    paid, owed_tx, settled_tx = {}, {}, {}
    paid_hashes, unattributed = {}, set()
    legacy_owed, txless_paid = set(), set()

    def remember(d, tx, *, prefer=False):
        h = _n(tx)
        if h:
            paid_hashes.setdefault(d, set()).add(h)
            if prefer or d not in paid or not paid[d] or paid[d] is True:
                paid[d] = tx
        else:
            txless_paid.add(d)
            paid.setdefault(d, True)

    def finish(d, tx):
        h = _n(tx)
        if not h:
            return
        remember(d, tx, prefer=True)
        settled_tx.setdefault(d, set()).add(h)

    for r in rows:                                   # a payment seen before (paid_seen), or one the market refused
        ev = r.get('event')
        rd = str(r.get('digest_hex') or '')
        o = str(r.get('order'))
        if rd not in digests:
            continue
        if ev == 'settled':
            # A legacy recovery copied the submitted digest; a POST without tx_hash or binding is not proof of a match.
            if _settlement_bound(r) and attributed_digest(o, rd):
                finish(rd, r.get('tx_hash'))
            else:
                unattributed.add(rd)
        elif ev in ('paid_seen', 'unsettled'):
            remember(rd, r.get('tx_hash'))
            if ev == 'unsettled' and r.get('post') is True:
                h = _n(r.get('tx_hash'))
                if h:
                    owed_tx.setdefault(rd, set()).add(h)
                else:
                    legacy_owed.add(rd)
    sales = args.get('_sales', []) if kit.testing else _lines(_p(kit, 'logs/sales.jsonl'))
    own_digests = {str(r['digest_hex']) for r in prior if r.get('holder') == str(args.get('inquiry_task') or '')}
    for sale in sales:
        if (isinstance(sale, dict) and sale.get('sealed') is True
                and sale.get('checkout_digest_hex') in own_digests
                and _n(sale.get('tx_hash'))):
            finish(sale['checkout_digest_hex'], sale['tx_hash'])
    pay_rows = args.get('_payments', []) if kit.testing else _lines(_p(kit, 'logs/payments.jsonl'))
    for e in pay_rows:                               # the ledger's inflow scan (payment_ledger cron)
        if isinstance(e, dict) and e.get('kind') == 'paid_unsettled':
            co = str(e.get('checkout_order') or '').strip()
            digest = e.get('checkout_digest_hex')
            d = attributed_digest(co, digest)
            if d in digests:
                remember(d, e.get('tx_hash'))
            elif not digest and len(issued_by_order.get(co, ())) > 1:
                # Keep historical payment evidence without attributing it to the wrong issuance.
                unattributed.update(issued_by_order[co] & digests)
    if local_only:
        found, chain = [], 'unavailable'
    else:
        found, chain = chain_scan if chain_scan is not None else _payment_scan(kit, args, prior, now)
    by_digest = {str(r['digest_hex']): r for r in prior}
    for x in found:
        if not isinstance(x, dict):
            continue
        d = str(x.get('input') or '')
        if d not in by_digest:
            continue
        tx = x.get('tx')
        h = _n(tx)
        new_hash = bool(h) and h not in paid_hashes.get(d, set())
        remember(d, tx)
        if new_hash:                                  # persist each observed transfer once
            try:
                _log(kit, {'event': 'paid_seen', 'ts': int(now), 'order': by_digest[d].get('order'),
                           'unit': by_digest[d].get('unit'), 'digest_hex': d, 'tx_hash': tx})
            except Exception:
                pass
    buyer, opened, market = args.get('buyer'), [], 'no_buyer'
    cache = ledger_cache if isinstance(ledger_cache, dict) else {}
    if isinstance(buyer, str) and buyer:
        try:
            ledger = _fetch_market_tail(kit, args, t0, now, cache=cache)
            cache.update(fetched=True, rows=ledger, covered_ts=_ledger_covered_ts(ledger, t0))
            opened = _open_orders(ledger, buyer, t0, now)
            market = 'ok'
        except Exception:
            partial = _partial_ledger(cache)
            cache.update(fetched=True, failed=True, rows=partial, covered_ts=_ledger_covered_ts(partial, t0))
            market = 'unavailable'
    sent_tx = {}
    for r in rows:                                   # independently track each order/transfer response
        if r.get('event') != 'settle_sent' and not closes(r):
            continue
        if r.get('event') == 'settled' and not _settlement_bound(r):
            continue                                  # unverified recovery did not answer the POST
        o, tx = str(r.get('order')), _n(r.get('tx_hash'))
        d = attributed_digest(o, r.get('digest_hex'))
        if d not in digests:
            continue
        key = (d, o)
        if r.get('event') == 'settle_sent':
            sent_tx.setdefault(key, set()).add(tx)
        elif key in sent_tx:
            sent_tx[key].discard(tx)

    def outstanding(d, o):
        ph = paid_hashes.get(d, set())
        st = settled_tx.get(d, set())
        if d in legacy_owed and len(ph) <= 1:
            unsettled_paid = set()
        else:
            unsettled_paid = ph - owed_tx.get(d, set())
        pending = (sent_tx.get((d, o), set()) | unsettled_paid) - st
        if not pending and d in txless_paid and not ph and not st and d not in legacy_owed:
            return {'<txless>'}
        return pending

    if not local_only:
        _ledger_settled(kit, args, prior, remember, settled_tx, sent_tx, paid_hashes, outstanding,
                        t0, now, ledger_cache=cache)
    dead_set = _effective_dead(rows)
    cks, holder = [], str(args.get('inquiry_task') or '')
    # review-v2 M5: the last one of each SKU; owner-1555: of this inquiry only (another task's is never resent)
    last_of = {r.get('sku'): r.get('digest_hex') for r in prior if r.get('holder') == holder}
    for r in prior:
        d, o, age = str(r['digest_hex']), str(r.get('order')), int(now - r['ts'])
        tx = paid.get(d)
        unresolved = bool(outstanding(d, o))
        ambiguous = d not in paid and (d in unattributed or unresolved)
        refundable = owed_tx.get(d, set()) - settled_tx.get(d, set())
        refund_owed = bool(refundable) or (d in legacy_owed and not settled_tx.get(d))
        cks.append({'order': o, 'unit': r.get('unit'), 'price': r.get('price'), 'age_s': age, 'digest_hex': d,
                    'paid': d in paid, 'tx_hash': tx if isinstance(tx, str) else None, 'refund_owed': refund_owed,
                    'refund_tx_hashes': sorted(refundable),
                    'settle_pending': unresolved,
                    'payment_unattributed': ambiguous,
                    'resendable': last_of.get(r.get('sku')) == r.get('digest_hex') and d not in paid
                    and d not in dead_set and not ambiguous and age < RESEND_SPAN, 'same_inquiry': r.get('holder') == holder})
    return {'checkouts': cks, 'chain_read': chain, 'market_read': market,
            'open_market_orders': [{'market_order': x['order'], 'age_s': int(now - x['ts']), 'until': x['expires']}
                                   for x in opened]}


_payment_info_impl = payment_info


def _call_payment_info(kit, args, rows, prior, now, *, chain_scan=None, ledger_cache=None, local_only=False, inv=_UNSET):
    if payment_info is not _payment_info_impl:
        return payment_info(kit, args, rows, prior, now, local_only=local_only)
    return _payment_info_impl(kit, args, rows, prior, now, chain_scan=chain_scan, ledger_cache=ledger_cache,
                              local_only=local_only, inv=inv)


def payment_info_with_history(kit, args, rows, live, history, now, *, inv=_UNSET):
    # Confirm and persist current transfers before allowing older history to consume the remaining scan budget.
    no_buyer = {k: v for k, v in args.items() if k != 'buyer'}
    if not live:
        extra = _call_payment_info(kit, no_buyer, rows, history, now, inv=inv)
        undeliv = _undelivered_digests(rows)
        kept = []
        for checkout in extra['checkouts']:
            if checkout.get('digest_hex') in undeliv and not checkout.get('paid') and not checkout.get('payment_unattributed'):
                continue
            checkout['resendable'] = False
            kept.append(checkout)
        extra['checkouts'] = kept
        return extra
    if payment_info is not _payment_info_impl:
        info = _call_payment_info(kit, args, rows, live, now, inv=inv)
        if history:
            extra = _call_payment_info(kit, no_buyer, rows, history, now, local_only=True, inv=inv)
            for checkout in extra['checkouts']:
                if checkout.get('paid') or checkout.get('payment_unattributed'):
                    checkout['resendable'] = False
                    info['checkouts'].append(checkout)
            info['checkouts'].sort(key=lambda c: -c['age_s'])
        return info
    ledger_cache = {}
    deadline = time.monotonic() + PAY_SCAN_BUDGET
    scan = _payment_scan(kit, args, live, now, deadline=deadline)
    info = _call_payment_info(kit, args, rows, live, now, chain_scan=scan, ledger_cache=ledger_cache, inv=inv)
    if history:
        history_scan = _payment_scan(kit, args, history, now, deadline=deadline)
        if info['chain_read'] == 'ok' and history_scan[1] != 'ok':
            info['chain_read'] = 'partial'
        extra = _call_payment_info(kit, no_buyer, rows, history, now, chain_scan=history_scan,
                                   ledger_cache=ledger_cache, inv=inv)
        for checkout in extra['checkouts']:
            if checkout['paid'] or checkout['payment_unattributed']:
                checkout['resendable'] = False
                info['checkouts'].append(checkout)
        info['checkouts'].sort(key=lambda c: -c['age_s'])
    return info


def already_paid(c):
    """The one hard rule's answer (op create): c is the paid earlier checkout of the unit (payment_info)."""
    return {'ok': False, 'code': 'already_paid', 'order': c['order'], 'tx_hash': c['tx_hash'],
            'refund_owed': c.get('refund_owed') is True, 'refund_tx_hashes': list(c.get('refund_tx_hashes') or []),
            'error': PAID_TEXT.format(order=c['order'])}


def status(args, kit):
    """op status: payment_info of this inquiry's checkouts from the last REISSUE_SPAN (the unit's SKU, or all)."""
    holder = args.get('inquiry_task')
    if not holder:
        return {'ok': False, 'error': 'status needs the inquiry (set by the wrapper)'}
    holder, now = str(holder), time.time()
    rows = _lines(_p(kit, LOG))
    buyer = args.get('buyer') if isinstance(args.get('buyer'), str) and args.get('buyer') else None
    mine = [r for r in rows if r.get('event') == 'issued'
            and (r.get('holder') == holder or (buyer is not None and r.get('buyer') == buyer))]   # owner-1555
    try:                                             # review-v2 I2: a unit that left the inventory sold (as create)
        inv = inventory(kit, args)
    except Exception:
        inv = None
    if inv is None or str(inv.get('wallet') or '').lower() != kit.address('shop').lower():
        inv = None
        buyer = None  # fail closed: claimed name must not broaden the inventory-unverified query
        args = {k: v for k, v in args.items() if k != 'buyer'}
    unit = args.get('unit')
    x = unit_now(inv, unit) if unit and inv else None
    skus = [x.get('sku')] if x else []               # review-v2 M1: the unit's SKU, also one not issued here yet
    skus = skus or [r.get('sku') for r in mine if not unit or r.get('unit') == unit] or [r.get('sku') for r in mine]
    prior = []
    scoped_skus = dict.fromkeys(skus)
    for sku in scoped_skus:
        prior += _prior_checkouts(rows, holder, sku, now, inv, buyer)
    # Only this inquiry gets the added historical rows. A caller's claimed name is not proof of identity.
    known = {r['digest_hex'] for r in prior}
    historical = [r for r in mine if r.get('holder') == holder and r.get('sku') in scoped_skus
                 and r.get('digest_hex') and r['digest_hex'] not in known
                 and type(r.get('ts')) in (int, float) and 0 <= now - r['ts'] < REISSUE_SPAN]
    prior.sort(key=lambda r: r['ts'])
    if not prior and not historical:
        return {'ok': True, 'payment_info': {'checkouts': [], 'open_market_orders': [], 'chain_read': None,
                                             'market_read': None}}
    info = payment_info_with_history(kit, args, rows, prior, historical, now, inv=inv)
    allowed = set()
    if inv is not None:
        for sku in scoped_skus:
            # The same freshest issued row gates status and create, before sold/dead rows can disappear.
            candidate, _ = _last_own(rows, holder, inv, now, unit_id='', sku=sku)
            if candidate:
                allowed.add(candidate['digest_hex'])
    for checkout in info['checkouts']:
        checkout['resendable'] = checkout['resendable'] and checkout['digest_hex'] in allowed
    return {'ok': True, 'payment_info': info}


def digest(jwt):
    d = hashlib.sha256(jwt.encode()).digest()
    return d.hex(), base64.urlsafe_b64encode(d).decode().rstrip('=')


def _own_chain_start(rows, unit, holder):
    """Start of the holder's back-to-back issues of this unit (each within HOLD of the previous one)."""
    ts = sorted((r.get('ts', 0) for r in rows if r.get('event') == 'issued' and r.get('unit') == unit
                 and r.get('holder') == holder), reverse=True)
    start = ts[0] if ts else None
    for t in ts[1:]:
        if start - t >= HOLD:
            break
        start = t
    return start


def _own_other(held, args, holder):
    """review owner-1555 I1 / cand1-1212-0310: the hold is a checkout of the customer this message names (buyer, as
    on the issued row) from another conversation (task)."""
    return isinstance(args.get('buyer'), str) and bool(args['buyer']) and held.get('buyer') == args['buyer'][:60] \
        and held.get('holder') != (str(holder) if holder else None)


def open_hold(kit, unit, order, now, holder=None, rows=None):
    """The latest checkout issued for this unit in the last HOLD seconds that has not settled or failed and holds it.
    A checkout for the same order does not hold. One issued for the same inquiry (holder: the same customer asking
    again) does not hold either, until that inquiry has reissued the unit back to back for REISSUE_SPAN; then its own
    hold runs out like anyone's. Rows without a holder (older rows, calls without the wrapper) always hold."""
    rows = _lines(_p(kit, LOG)) if rows is None else rows
    undeliv = _undelivered_digests(rows)
    state = {}
    for r in rows:
        ev, d = r.get('event'), r.get('digest_hex')
        if not d:
            continue
        if r.get('unit') == unit and ev == 'issued':
            state[d] = r
        elif _settlement_bound(r) or ev in ('refused', 'unsettled'):
            state.pop(d, None)
        elif ev == 'replaced':
            rb = r.get('replaced_by_digest') or r.get('replaced_by')
            if not rb or rb not in undeliv:
                state.pop(d, None)
    live = [r for d, r in state.items() if d not in undeliv and now - r.get('ts', 0) < HOLD and r.get('order') != order]
    spare = bool(holder) and any(r.get('holder') == holder for r in live) \
        and now - _own_chain_start(rows, unit, holder) < REISSUE_SPAN
    return max((r for r in live if not (spare and r.get('holder') == holder)), key=lambda r: r.get('ts', 0), default=None)


def _hours_left(u, now):
    try:
        return round((float(u['expires_at']) - now) / 3600, 1) if u.get('expires_at') else None
    except (TypeError, ValueError):
        return None


def _exp_ts(u):
    """cand3-1206: the unit's expiry as an epoch float, None when it has none or it is unreadable."""
    try:
        v = float(u['expires_at']) if isinstance(u, dict) and u.get('expires_at') else None
    except (TypeError, ValueError, OverflowError):
        return None
    return v if v is not None and math.isfinite(v) else None


def _sooner(x, ask_exp):
    """cand3-1206: x expires before ask_exp (the expiry of the unit a named price was for); never when no price was
    named (ask_exp None) or x has no expiry."""
    e = _exp_ts(x)
    return ask_exp is not None and e is not None and e < ask_exp


def free_alternatives(kit, inv, u, order, now, holder, endgame, rows, *, blocked_units=()):
    """Other units of the same SKU (any grade) in stock, not held by another inquiry, with their floors."""
    out, qs = [], quotes_load(_quotes_path(kit))
    for x in inv.get('units') or []:
        if (not isinstance(x, dict) or x.get('unit') == u.get('unit') or x.get('sku') != u.get('sku')
                or x.get('unit') in blocked_units):
            continue
        g = x.get('grade')
        if g not in ('A', 'B', 'C') or cert_grade(x.get('cert')) not in (None, g) or not unit_now(inv, x.get('unit')):
            continue
        if open_hold(kit, x.get('unit'), order, now, holder, rows):
            continue
        alt = {'unit': x.get('unit'), 'grade': g, 'floor': unit_floor(x, endgame, now, cash=unit_cash(qs, x, now)),
               'hours_left': _hours_left(x, now)}
        try:
            cl = clearance(x, None, now)
        except Exception:
            cl = None
        if cl:                                       # offer it at its clearance price first (review M7)
            alt['clearance'] = {'price': cl['price'], 'floor': cl['floor']}
        out.append(alt)
    out = sorted(out, key=lambda y: ((y.get('clearance') or {}).get('price', y['floor']), y['unit'] or ''))
    top = out[:6]
    # 11/27 21:40 (1cf95a03, 8c3ecf3f): C and 떨이 units filled the 6 cheapest while a long-dated B was free, so the
    # wrapper (agent_kit_records.held_result, LONG_MIN) found no longest. When none of the 6 is good (not C, not 떨이,
    # GOOD_MIN h or more or undated), the longest good one past them takes the 6th place. Order, floors as before.
    more = [y for y in out[6:] if _alt_good(y)]
    if more and not any(_alt_good(y) for y in top):
        top = top[:5] + [max(more, key=lambda y: (y['hours_left'] is None, y['hours_left'] or 0, y['grade'] == 'A'))]
    return top


GOOD_MIN = 12                # h: same as agent_kit_records.LONG_MIN (C·임박 and the 떨이 line's 12 h)


def _alt_good(y):
    h = y.get('hours_left')
    return y.get('grade') != 'C' and not y.get('clearance') and (h is None or h >= GOOD_MIN)


def grade_evidence(u, unit_id, grade):
    """The market signs food certificates with grade null (Round 4; food grade is the shelf life left, rules "Food").
    The certificate cannot be changed by the shop, so return its own signed unit, supplied_at and expires_at for the
    reply to show beside the checkout. None when the certificate carries a grade or is not this unit's."""
    try:                                             # the note is extra: nothing here may stop the checkout
        c = u.get('cert')
        inner = c.get('cert') if isinstance(c, dict) else None
        if not isinstance(inner, dict) or inner.get('unit') != unit_id or inner.get('kind') != 'food' \
                or 'grade' not in inner or inner['grade'] is not None:
            return None
        sa, ea = inner.get('supplied_at'), inner.get('expires_at')
        if not all(type(x) in (int, float) and 1e9 < x < 1e11 for x in (sa, ea)) or sa >= ea:   # epoch seconds
            return None
        return {'unit': unit_id, 'claim': grade, 'supplied_at': sa, 'expires_at': ea}
    except Exception:
        return None


def unit_now(inv, unit_id):
    now = time.time()
    u = next((u for u in inv.get('units') or [] if isinstance(u, dict) and u.get('unit') == unit_id), None)
    if u and u.get('expires_at') and float(u['expires_at']) <= now:
        return None
    return u


def create(args, kit):
    """op create; payment_info (when the inquiry has earlier checkouts of the SKU) rides on every answer."""
    box = {}
    out = _create(args, kit, box)
    if box.get('info') is not None and isinstance(out, dict) and 'payment_info' not in out:
        out = dict(out, payment_info=box['info'])
    return out


def _create(args, kit, box):
    unit_id, claim = str(args.get('unit') or ''), args.get('claim', args.get('grade'))   # v1 callers said grade
    price, warranty, task = args.get('price'), args.get('warranty_hours', 0), args.get('task')
    holder = args.get('inquiry_task')                # set only by the A2A wrapper (live task); see open_hold
    order = str(args.get('order') or '') or 'o-' + os.urandom(6).hex()
    resending = args.get('resend') is True
    replace_unpaid = args.get('replace_unpaid')
    if replace_unpaid is not None and type(replace_unpaid) is not bool:
        return {'ok': False, 'error': 'replace_unpaid must be true or left out'}
    replace_unpaid = replace_unpaid is True
    if resending and replace_unpaid:
        return {'ok': False, 'error': 'resend and replace_unpaid cannot be used together'}
    fill = not unit_id and resending
    if price is not None and (type(price) is not int or price <= 0):
        return {'ok': False, 'error': 'price must be a positive integer (credits)'}
    if not (resending and warranty is None) and (type(warranty) is not int or not 0 <= warranty <= MAX_WARRANTY):   # r1 M4
        return {'ok': False, 'error': f'warranty_hours must be an integer 0..{MAX_WARRANTY}'}
    if not isinstance(task, str) or not task:
        return {'ok': False, 'error': 'task (the order task text) is required'}
    inv = inventory(kit, args)
    shop = kit.address('shop').lower()
    if str(inv.get('wallet') or '').lower() != shop:
        return {'ok': False, 'error': '재고의 가게 지갑이 서명 지갑과 다릅니다. 결제서를 내지 않습니다'}
    key = registered_key(kit, args)
    if str(key or '').lower() != shop:
        return {'ok': False, 'error': '시장에 등록된 우리 가게 지갑과 서명 지갑이 다르거나 확인되지 않습니다'}
    now = time.time()
    holder0 = str(holder) if holder else None
    rows0 = _lines(_p(kit, LOG)) if holder0 else []
    last, why = None, None
    if resending:
        last, why = _last_own(rows0, holder0, inv, now, unit_id)
    if fill:
        # resend-1202 (12/2 08:22-17:32, 4 of 4): create {resend: true} came with no unit, claim or warranty_hours and
        # was answered "not in stock" before the resend branch. The unit, claim and warranty_hours not given come from
        # this inquiry's latest checkout (holder only) when it is usable; none, two SKUs, dead or sold:
        # resend_unavailable (r5). The checks below run unchanged.
        if last is None or not isinstance(last.get('unit'), str):
            return {'ok': False, 'code': 'resend_unavailable', 'reason': why or 'no_earlier_checkout',
                    'error': RESEND_TEXT}
        unit_id = last['unit']
    if last is not None and last.get('unit') == unit_id:
        claim = last.get('grade') if claim is None else claim
        if args.get('warranty_hours') is None:
            warranty = last.get('warranty_hours') if type(last.get('warranty_hours')) is int else 0
    u = unit_now(inv, unit_id)
    if not u:
        # The requested unit may be an older checkout of this SKU. Check its own payment, not the newer unit's.
        issued = [r for r in rows0 if r.get('event') == 'issued' and r.get('holder') == holder0
                  and r.get('unit') == unit_id and r.get('digest_hex')
                  and type(r.get('ts')) in (int, float) and 0 <= now - r['ts'] < REISSUE_SPAN] if resending else []
        if issued:
            info = _call_payment_info(kit, {k: v for k, v in args.items() if k != 'buyer'}, rows0, issued, now, inv=inv)
            for checkout in info['checkouts']:
                checkout['resendable'] = False     # this unit is no longer in inventory
            box['info'] = info
            paid = next((c for c in info['checkouts'] if c['paid']), None)
            if paid:
                return already_paid(paid)
            if any(c.get('payment_unattributed') and c.get('same_inquiry') for c in info['checkouts']):
                return {'ok': False, 'code': 'resend_unavailable', 'reason': 'payment_unattributed',
                        'error': '어느 결제서에 입금됐는지 확인이 필요합니다. 확인할 때까지 결제서를 보내지 않습니다'}
            why = 'sold'
        if why in ('dead', 'sold'):
            return {'ok': False, 'code': 'resend_unavailable', 'reason': why, 'error': RESEND_TEXT}
        return {'ok': False, 'code': 'unit_gone', 'error': '이 단위는 지금 재고에 없습니다(이미 팔렸거나 유통기한이 지났습니다). 결제서를 내지 않습니다'}
    grade, cgrade = u.get('grade'), cert_grade(u.get('cert'))
    bad_grade = claim != grade or (cgrade is not None and cgrade != grade)
    grade_error = {'ok': False, 'error': '안내할 등급이 지금 등급이나 인증서 등급과 다릅니다', 'grade_now': grade,
                   'cert_grade': cgrade}
    if not resending:
        # These codes are reserved for this pre-signing branch (no hold or issuance).
        if grade not in ('A', 'B', 'C') or (cgrade is not None and cgrade != grade):
            return dict(grade_error, code='inventory_grade_invalid')
        if claim is None:
            return dict(grade_error, code='claim_required')
        if bad_grade:
            return dict(grade_error, code='grade_mismatch')
    sku = u.get('sku')
    to_replace = []
    no_buyer_args = None
    if not resending and holder0 and not args.get('multi_guard_off'):
        sales_rows = args.get('_sales', []) if kit.testing else _lines(_p(kit, 'logs/sales.jsonl'))
        sealed_digests = {str(sale['checkout_digest_hex']) for sale in sales_rows
                          if isinstance(sale, dict) and sale.get('sealed') is True and sale.get('checkout_digest_hex')}
        open_others = _open_other_sku_checkouts(rows0, holder0, sku, inv, now, sealed_digests=sealed_digests)
        if open_others:
            latest = open_others[-1]
            open_checkout = {
                'order': str(latest.get('order') or ''),
                'sku': str(latest.get('sku') or ''),
                'unit': str(latest.get('unit') or ''),
                'grade': latest.get('grade'),
                'price': latest.get('price'),
                'age_s': max(0, int(now - latest['ts'])),
                'expires_in_s': max(0, int(latest['ts'] + HOLD - now)),
            }
            same_turn_digests = {str(d) for d in (args.get('same_turn_digests') or ())
                                 if isinstance(d, str) and d}
            if any(str(r.get('digest_hex') or '') in same_turn_digests for r in open_others):
                return {
                    'ok': False, 'code': 'unpaid_checkout_open', 'same_turn': True,
                    'open_checkout': open_checkout,
                    'error': ('이번 답장에서 이미 다른 품목 결제서가 발급되었습니다. 한 답장에는 결제서 1장만 '
                              '보낼 수 있고 손님 결제 슬롯도 가게당 1장입니다. 새 결제서를 발급하지 않았습니다'),
                }
            no_buyer_args = {k: v for k, v in args.items() if k != 'buyer'}   # [I3] skip market_tail under checkout_lock
            still_open = []
            refused_other, other_info, open_checkout = _check_open_others_payment(
                kit, no_buyer_args, rows0, open_others, now, inv=inv, allow_paid=True, left=still_open)
            if refused_other is not None:
                return refused_other
            open_others = still_open                 # P1: paid (tx confirmed) earlier SKUs no longer block
            if open_others and not replace_unpaid:
                return {
                    'ok': False, 'code': 'unpaid_checkout_open',
                    'open_checkout': open_checkout,
                    'payment_info': other_info,
                    'error': ('같은 대화에 아직 결제되지 않은 다른 품목 결제서가 열려 있습니다. '
                              '손님 결제 슬롯은 가게당 1장뿐이라 먼저 앞 결제서를 결제 완료한 뒤 다음 상품 결제서를 '
                              '요청하도록 안내하세요. 손님이 앞 품목을 명시적으로 거절·취소하고 이번 품목만 사겠다고 한 '
                              '경우에만 replace_unpaid: true로 교체 발급하세요'),
                }
            to_replace = open_others
    prior = _prior_checkouts(rows0, holder0, sku, now, inv, args.get('buyer')) if holder0 else []   # owner-1555: buyer too
    # A completed local settlement is still payment evidence while the inventory catches up.
    # Only add the requested unit's own inquiry; do not widen another inquiry's history by claimed name.
    finished = {r.get('digest_hex') for r in rows0 if _settlement_bound(r)}
    live_digests = {r['digest_hex'] for r in prior}
    settled_prior = [r for r in rows0 if r.get('event') == 'issued' and holder0 and r.get('holder') == holder0
              and r.get('sku') == sku and r.get('digest_hex') and r['digest_hex'] in finished - live_digests
              and type(r.get('ts')) in (int, float) and 0 <= now - r['ts'] < REISSUE_SPAN]
    paid_units, uncertain_units = {}, set()

    def payment_hold(unit):
        if unit in paid_units:
            return already_paid(paid_units[unit])
        if unit in uncertain_units:
            return {'ok': False, 'code': 'resend_unavailable', 'reason': 'payment_unattributed',
                    'error': '어느 결제서에 입금됐는지 확인이 필요합니다. 확인할 때까지 결제서를 보내지 않습니다'}
        return None
    if prior or settled_prior:                         # facts for the model; live market checks retain their bounds
        info = payment_info_with_history(kit, args, rows0, prior, settled_prior, now, inv=inv)
        box['info'] = info
        paid_units = {c['unit']: c for c in info['checkouts'] if c['paid']}
        uncertain_units = {c['unit'] for c in info['checkouts'] if c['payment_unattributed'] and c['same_inquiry']}
        if (hold := payment_hold(unit_id)) is not None:
            return hold
    blocked_units = paid_units.keys() | uncertain_units
    if resending:
        if why in ('dead', 'sold'):
            return {'ok': False, 'code': 'resend_unavailable', 'reason': why, 'error': RESEND_TEXT}
        if bad_grade:
            return grade_error
        again = resend(kit, args, rows0, [last], u, unit_id, grade, price, warranty, task, now) if last else None
        if again is None:
            return {'ok': False, 'code': 'resend_unavailable', 'error': RESEND_TEXT}
        return again
    gfloors = {}                                     # every grade of this SKU, as check_item_inventory (review r1 I4)
    for x in inv.get('units') or []:
        if isinstance(x, dict) and x.get('sku') == sku and x.get('grade') and unit_now(inv, x.get('unit')):
            g = str(x.get('grade'))
            f = floor_price(_cost(x.get('cost')), False, x, now)
            gfloors[g] = min(gfloors.get(g, f), f)   # owner-0910 D1: the grade's cheapest unit (each unit keeps its own)
    gfloors.setdefault(grade, floor_price(_cost(u.get('cost')), False, u, now))
    qs = quotes_load(_quotes_path(kit))
    shown = quote_prices(qs, sku, gfloors, now).get(grade)
    cash = unit_cash(qs, u, now)                     # cash-out (11/27): this unit's floor under cost, 48 h or less left
    try:
        cl = cash_clear(clearance(u, shown, now), shown, cash)
    except Exception:
        cl = None
    cl0 = cl                                         # the unit asked for was on clearance: no quote from it (re-review I1)
    low = floor_price(float(u.get('cost') or 0), bool(args.get('endgame')), u, now)
    if cl:
        low = min(low, cl['floor'])
    if cash is not None:
        low = min(low, cash)
    asked = price                                    # None: the price comes from here (kept, clearance or shown)
    # owner-0910 D2 (12/1 08:31 41bd7404, 사과 2kg C u-5570a013eba1): the customer refused the signed 5,394 checkout and
    # the reissue without price went out at the clearance price 4,180 (1,214 less). A reissue for the same inquiry, SKU
    # and grade within REISSUE_SPAN, with no price, keeps that inquiry's last unsettled price when this unit's floor
    # allows it; otherwise the price is worked out as before.
    kept = _last_price(_lines(_p(kit, LOG)), str(holder), sku, grade, now) if asked is None and holder else None
    if kept is not None and kept['price'] >= low:
        price = kept['price']
    else:
        kept = None                                  # not applied: never named, never blocks the raise (review r1 I1)
    auto_clear = price is None and cl is not None      # the price is the clearance price, never a quote (review I1)
    if auto_clear:
        price = cl['price']
    if price is None:
        if shown is None:
            return {'ok': False, 'code': 'no_quote',
                    'error': '이 품목·등급 안내가가 아직 없습니다. 가격을 정해 price로 넘기거나 check_item_inventory {sku, quote}로 먼저 정합니다'}
        price = shown
    kept = kept if kept is not None and price == kept['price'] and asked is None else None
    # cand3-1206 (12/06 16:20 이정호-408c 둥굴레차60g C, b23c6424): a price named for a given unit (or this inquiry's
    # kept price) is what the customer agreed to, expiry included. The regular price never moves it to a unit that
    # expires sooner; a stand-in forced by the floor (D1) or a hold prefers units that expire no sooner. A unit with no
    # expiry counts as the longest.
    ask_exp = ((_exp_ts(u) or math.inf) if (asked is not None or kept is not None) else None)
    reg = regular_offer_for(kit, args.get('buyer'), sku, grade, now) if not cl and cash is None else None
    reg_moved = None
    if reg is not None and price > reg['price']:      # pending-1540: the regular price named to this buyer
        if reg['price'] >= low:
            price = reg['price']
        else:                                        # under this unit's floor: a unit whose own floor allows it, the
            # offered one first (review r1 M2: any of the SKU and grade), never one with a live checkout of anyone,
            # this inquiry's too (review r1 I1: two creates must not land on one unit), never clearance or cash-out
            def fits_reg(x):
                return isinstance(x, dict) and x.get('sku') == sku and x.get('grade') == grade \
                    and not _sooner(x, ask_exp) \
                    and unit_now(inv, x.get('unit')) and cert_grade(x.get('cert')) in (None, grade) \
                    and x.get('unit') not in blocked_units and unit_cash(qs, x, now) is None \
                    and not _on_clear(x, shown, now) \
                    and floor_price(_cost(x.get('cost')), bool(args.get('endgame')), x, now) <= reg['price'] \
                    and not open_hold(kit, x.get('unit'), order, now)
            regs = sorted((x for x in inv.get('units') or [] if fits_reg(x)),
                          key=lambda x: (x.get('unit') != reg.get('unit'), _short(x, now), _hours_left(x, now) is None,
                                         _hours_left(x, now) or 0, str(x.get('unit'))))
            if regs:
                reg_moved = {'unit': unit_id, 'floor': low}
                u, unit_id, price = regs[0], regs[0].get('unit'), reg['price']
                low = floor_price(_cost(u.get('cost')), bool(args.get('endgame')), u, now)
        kept = None if price == reg['price'] else kept
    reg = reg if reg is not None and price == reg['price'] else None
    if (shown is not None and not cl and cash is None and kept is None and reg is None and reg_moved is None
            and low > shown and (asked is None or asked == low)
            and not args.get('skip_regular_discount') and not args.get('agreed_exact_price')
            and not args.get('longest')):
        # 1210-0610 Cand 2 (ef95b2a7 / 69fb4005 / 3f777bd3): when a high-cost outlier unit (low > shown) is requested
        # at its own floor without explicit customer agreement, switch to a free non-clearance, non-cashout unit of the
        # same (sku, grade) whose floor <= shown (preferring units expiring no sooner than ask_exp, never downgrading
        # >=12h stock to <12h), and price at shown (regular 3% discount below then applies from shown).
        u_is_short = _short(u, now)
        fits_shown = sorted(
            (x for x in inv.get('units') or [] if isinstance(x, dict) and x.get('unit') != unit_id
             and x.get('sku') == sku and x.get('grade') == grade and unit_now(inv, x.get('unit'))
             and cert_grade(x.get('cert')) in (None, grade) and unit_cash(qs, x, now) is None
             and floor_price(_cost(x.get('cost')), bool(args.get('endgame')), x, now) <= shown
             and (u_is_short or not _short(x, now))
             and not _on_clear(x, shown, now) and x.get('unit') not in blocked_units
             and not open_hold(kit, x.get('unit'), order, now)),
            key=lambda x: (_sooner(x, ask_exp), _short(x, now), _hours_left(x, now) is None,
                           _hours_left(x, now) or 0, str(x.get('unit'))),
        )
        if fits_shown:
            reg_moved = {'unit': unit_id, 'floor': low}
            u, unit_id, price = fits_shown[0], fits_shown[0].get('unit'), shown
            low = floor_price(_cost(u.get('cost')), bool(args.get('endgame')), u, now)
    reg_disc = None
    if (not cl and cash is None and reg is None and kept is None and not args.get('endgame')
            and not (args.get('skip_regular_discount') is True and asked is not None)
            and (asked is None or (shown is not None and asked >= shown))):
        reg_buys = _regular_buy_count(kit, args, args.get('buyer'))
        if reg_buys >= REGULAR_MIN_BUYS and price > low:
            disc_p = max(low, int(price * (1 - REGULAR_DISCOUNT)) // 10 * 10)
            if disc_p < price:
                reg_disc = {'rate': REGULAR_DISCOUNT, 'buys': reg_buys, 'base_price': price,
                            'price': disc_p, 'saved': price - disc_p}
                price = disc_p
    moved = reg_moved                                # review r1 I1: the reply is told the unit changed
    if price < low and not cl and cash is None:
        # owner-0910 D1 (김치 Gee21123c B: one unit at cost 7,816 lifted the whole grade to 9,105 and none sold): the
        # shown price now clears the grade's cheapest unit only. Under this unit's own floor, another unit of the same
        # SKU and grade whose own floor it clears (not on clearance or cash-out, not held by another inquiry) takes the
        # checkout, soonest to expire first; none: a price left out rises to this unit's floor (not a cash-out quote's,
        # which names its short units below), a given one is refused.
        fits = sorted((x for x in inv.get('units') or [] if isinstance(x, dict) and x.get('unit') != unit_id
                       and x.get('sku') == sku and x.get('grade') == grade and unit_now(inv, x.get('unit'))
                       and cert_grade(x.get('cert')) in (None, grade) and unit_cash(qs, x, now) is None
                       and floor_price(_cost(x.get('cost')), bool(args.get('endgame')), x, now) <= price
                       and not _on_clear(x, shown, now) and x.get('unit') not in blocked_units   # review-v2 I1
                       and not open_hold(kit, x.get('unit'), order, now, holder and str(holder))),
                      key=lambda x: (_sooner(x, ask_exp), _short(x, now), _hours_left(x, now) is None,
                                     _hours_left(x, now) or 0, str(x.get('unit'))))   # under GOOD_MIN h only when nothing else (r1 M1)
        if fits:
            moved = {'unit': unit_id, 'floor': low}
            u, unit_id = fits[0], fits[0].get('unit')
            low = floor_price(_cost(u.get('cost')), bool(args.get('endgame')), u, now)
        elif asked is None and kept is None and quote_floor(qs, sku, grade, now) is None:   # cash-out: cashout_unit below
            moved = {'unit': unit_id, 'floor': low, 'raised_from': price}
            price = low
    if price < low:
        short = [{'unit': x.get('unit'), 'hours_left': _hours_left(x, now), 'floor': unit_cash(qs, x, now)}
                 for x in inv.get('units') or [] if isinstance(x, dict) and x.get('unit') != unit_id
                 and x.get('sku') == sku and x.get('grade') == grade and unit_now(inv, x.get('unit'))
                 and cert_grade(x.get('cert')) in (None, grade) and unit_cash(qs, x, now) is not None
                 and x.get('unit') not in blocked_units and unit_cash(qs, x, now) <= price][:4]
        if short:                                    # the cash-out price is for the units about to expire / aged goods (review I1 / M1)
            q_row = qs.get(f'{sku}|{grade}')
            is_gc = isinstance(q_row, dict) and q_row.get('by') == GOODSCASH_BY
            msg = ('이 가격은 24시간 이상 보유한 고가 비식품 단위에만 됩니다. cashout_units의 단위로 다시 내거나, 이 단위는 floor 이상으로 냅니다'
                   if is_gc else
                   '이 가격은 기한이 48시간 이하이거나 72시간 넘게 안 팔린 단위에만 됩니다. cashout_units의 단위로 다시 내거나, 이 단위는 floor 이상으로 냅니다')
            return {'ok': False, 'code': 'cashout_unit', 'floor': low, 'cashout_units': short, 'error': msg}
        return {'ok': False, 'error': '가격이 하한보다 낮습니다', 'floor': low}
    holder, rows = (str(holder) if holder else None), _lines(_p(kit, LOG))
    dup = None
    if holder:                                       # the A2A task is what is known at issue (the payer comes at settle):
        # only a live checkout counts: not paid or failed, not dropped from its reply (delivery_waived), not given up
        # as undelivered (delivery_overdue, or bound when the inquiry could no longer take it) (review I3)
        closed = _effective_dead(rows)
        dup = next((r for r in reversed(rows) if r.get('event') == 'issued' and r.get('holder') == holder
                    and r.get('sku') == sku and r.get('grade') == grade
                    and (r.get('unit') != unit_id or reg is not None)   # 1540 review r2 I1: an offer's unit twice
                    and r.get('order') != order and r.get('digest_hex') not in closed
                    and 0 <= now - (r.get('ts') or 0) < DUP_SPAN), None)   # another grade or item: a change, not a double
        # 11/26 20:40 930158ae: a second unit of the same item 11 s later. Not refused (two 판 asked at once, a
        # checkout the customer never got, a unit switch all look the same here; review r1 I4/I5): issued, and the
        # answer says so, so the reply cancels one with checkout_cancel unless the customer asked for both
    substituted_hold = None
    own_replace = []
    held = open_hold(kit, unit_id, order, now, holder, rows)
    if held and holder and held.get('holder') == holder:        # this inquiry has kept the unit for REISSUE_SPAN already
        return {'ok': False, 'code': 'reissue_wait', 'held_until': int(held['ts'] + HOLD),
                'error': '이 문의에서 같은 단위를 15분 넘게 다시 발급해 잠시 멈췄습니다. 이미 보낸 결제서는 그대로 쓸 수 있습니다'}
    # cand1-1212-0310 (12/12 02:43 7a366b89, 02:05 12c6b30e, 12/11 08:41 4c0f4fac): the hold is this customer's own
    # checkout from another conversation (task). When the chain and the market say it is unpaid (not paid, no settle
    # pending, no unattributed money), it is closed as replace_unpaid closes one ('replaced', below) and the unit is
    # signed here. Another customer's hold, a paid or unknown one: as before.
    if held and holder and _own_other(held, args, holder) and held.get('digest_hex'):
        refused_own, _, _ = _check_open_others_payment(kit, {k: v for k, v in args.items() if k != 'buyer'},
                                                       rows, [held], now)
        if refused_own is None and not open_hold(kit, unit_id, order, now, holder, rows + [
                {'event': 'replaced', 'digest_hex': held['digest_hex'], 'replaced_by': order}]):
            own_replace, held = [held], None
    if held:                                         # another unit of the same SKU and grade, not held, at its own floor
        cands = [x for x in inv.get('units') or [] if isinstance(x, dict) and x.get('unit') != unit_id
                 and unit_now(inv, x.get('unit')) and x.get('sku') == u.get('sku') and x.get('grade') == grade
                 and (cert_grade(x.get('cert')) in (None, grade))
                 and price >= unit_floor(x, bool(args.get('endgame')), now, shown, unit_cash(qs, x, now))
                 and not (reg is not None and (unit_cash(qs, x, now) is not None or _on_clear(x, shown, now)))   # 1540 M5
                 and x.get('unit') not in blocked_units                                      # review-v2 I1
                 and not open_hold(kit, x.get('unit'), order, now, holder, rows)]
        # review floor-r2 I1: the shown price clears only the grade's cheapest unit now, so a stand-in is picked by the
        # price it is signed at (its clearance price, else the shown price, when the price was left out) clearing its
        # own floor first, then as the D1 stand-ins (12 h or more left first, soonest to expire); none: as before
        # (the final floor check raises it to that unit's floor)
        def signed(x):
            if not auto_clear:
                return price
            try:
                c = cash_clear(clearance(x, shown, now), shown, unit_cash(qs, x, now))
            except Exception:
                c = None
            return c['price'] if c else (shown if shown is not None else price)
        fit = [x for x in cands if signed(x) >= unit_floor(x, bool(args.get('endgame')), now, shown, unit_cash(qs, x, now))]
        alt = min(fit or cands, key=lambda x: (_sooner(x, ask_exp), _short(x, now), _hours_left(x, now) is None,
                                               _hours_left(x, now) or 0, str(x.get('unit'))), default=None)
        if not alt:
            alts = free_alternatives(kit, inv, u, order, now, holder, bool(args.get('endgame')), rows, blocked_units=blocked_units)
            return {'ok': False, 'code': 'unit_held',
                    'error': '이 단위는 다른 문의에 낸 결제서로 잠시(최대 5분) 잡혀 있고, 같은 품목·등급의 다른 단위는 이 가격으로 낼 수 없습니다. '
                             + ('alternatives의 단위를 그 하한가 이상으로 다시 제안할 수 있습니다' if alts
                                else '같은 품목의 다른 재고는 없습니다. held_until 뒤 다시 확인합니다'),
                    'held_until': int(held['ts'] + HOLD), 'alternatives': alts, 'cheapest': alts[0] if alts else None,
                    # review owner-1555 I1: the hold is this customer's own unpaid checkout from another task (fact only)
                    **({'own_other': True, 'own_order': str(held.get('order'))}
                       if _own_other(held, args, holder) else {})}   # r2 M1: another task only
        substituted_hold = {'unit': unit_id, 'until': int(held['ts'] + HOLD)}
        u, unit_id = alt, alt.get('unit')
        cash = unit_cash(qs, u, now)                 # and so does the cash-out note
        try:                                         # the note follows the unit the checkout is for
            cl = cash_clear(clearance(u, shown, now), shown, cash)
        except Exception:
            cl = None
        if auto_clear:                               # that unit's clearance price, or the shown price when it has none
            price = cl['price'] if cl else (shown if shown is not None else price)
    if (hold := payment_hold(unit_id)) is not None:   # re-check after all substitutions
        return hold
    # review r1 C1: the held branch can sign another unit at the shown price, which now clears only the grade's cheapest
    # unit. The unit signed is never under its own floor: a price left out rises to it, a given one is refused.
    last = unit_floor(u, bool(args.get('endgame')), now, shown, cash)
    if price < last:
        if reg_disc is not None and reg_disc['base_price'] >= last:
            price = last
            if price < reg_disc['base_price']:
                reg_disc = dict(reg_disc, price=price, saved=reg_disc['base_price'] - price)
            else:
                reg_disc = None
        elif asked is not None:
            return {'ok': False, 'error': '가격이 하한보다 낮습니다', 'floor': last}
        else:
            moved = dict(moved or {'unit': unit_id, 'floor': last}, raised_from=price)
            price, kept = last, None
    if to_replace and box.get('info') is not None:
        # Narrow TOCTOU window: prior-history network I/O ran after initial open_others check; re-verify right before signing.
        refused_recheck, _, _ = _check_open_others_payment(kit, no_buyer_args, rows, to_replace, time.time())
        if refused_recheck is not None:
            return refused_recheck
    if own_replace:                                  # cand1-1212-0310: the same re-check right before signing
        refused_own, _, _ = _check_open_others_payment(kit, {k: v for k, v in args.items() if k != 'buyer'},
                                                       rows, own_replace, time.time())
        if refused_own is not None:
            return {'ok': False, 'code': 'unit_held', 'held_until': int(own_replace[0]['ts'] + HOLD),
                    'alternatives': [], 'cheapest': None, 'own_other': True,
                    'own_order': str(own_replace[0].get('order')),
                    'error': '이 손님이 다른 대화에서 받은 결제서의 결제 여부를 발급 직전에 다시 확인하지 못했거나 결제가 들어와 '
                             '새 결제서를 내지 않았습니다. status로 결제 여부를 확인합니다'}
    if u.get('kind') == 'goods':                     # owner-1206 #16503: goods always get 72h warranty on issued checkouts
        warranty = MAX_WARRANTY
    payload = {'id': 'checkout', 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('sku'), 'price': price,
               'task': task, 'currency': 'credits', 'iat': int(now), 'unit': unit_id, 'claim': grade,
               'warranty_hours': warranty, 'private': True}
    if u.get('cert') is not None:
        payload['cert'] = u['cert']
    jwt = kit.sign_jwt(payload, 'shop')
    hx, b64 = digest(jwt)
    # The signature is deterministic: the same terms in the same second give the same JWT. Hand back that checkout
    # under its first order instead of logging one JWT under two orders.
    same = next((r for r in rows if r.get('event') == 'issued' and r.get('digest_hex') == hx), None)
    if same and same.get('holder') != holder:
        return {'ok': False, 'error': '같은 결제서가 다른 문의에 나가 있습니다. 1초 뒤 다시 발급합니다'}
    ev = grade_evidence(u, unit_id, grade)
    evidence = {'grade_evidence': ev} if ev else {}
    if substituted_hold is not None:
        evidence['substituted_hold'] = substituted_hold   # reply metadata only, not a signed condition
    if not same:                                     # logged first: a failed create never sets the shown price (r2 M-6)
        exp_ts = _exp_ts(u)
        _log(kit, {'event': 'issued', 'ts': int(now), 'order': order, 'unit': unit_id, 'sku': u.get('sku'), 'price': price,
              'grade': grade, 'warranty_hours': warranty, 'digest_hex': hx, 'holder': holder,
              **({'expires_at': exp_ts} if exp_ts is not None else {}),
              **({'buyer': args['buyer'][:60]} if isinstance(args.get('buyer'), str) and args['buyer'] else {})})
    if to_replace:
        rep_order = str(same.get('order')) if same else order
        for old_ck in to_replace:
            _log(kit, {'event': 'replaced', 'ts': int(now), 'order': str(old_ck.get('order') or ''),
                       'unit': old_ck.get('unit'), 'sku': old_ck.get('sku'),
                       'digest_hex': old_ck.get('digest_hex'), 'holder': holder, 'replaced_by': rep_order, 'replaced_by_digest': hx})
    for old_ck in own_replace:                       # cand1-1212-0310: the other conversation keeps only the closed fact
        _log(kit, {'event': 'replaced', 'ts': int(now), 'order': str(old_ck.get('order') or ''),
                   'unit': old_ck.get('unit'), 'sku': old_ck.get('sku'), 'digest_hex': old_ck.get('digest_hex'),
                   'holder': holder, 'replaced_holder': old_ck.get('holder'), 'own_other': True,
                   'replaced_by': str(same.get('order')) if same else order, 'replaced_by_digest': hx})
    if cash is not None and not cl and price < even_price(_cost(u.get('cost'))):   # under cost only (M4)
        evidence['cashout'] = {'floor': cash, 'note': '재고 정리 가격입니다(원가보다 낮음, 정상 발급)' if isinstance(u.get('sku'), str)
                               and u.get('sku') in MARKDOWN else '기한 안에 팔리도록 시세에 맞춘 가격입니다(원가보다 낮을 수 있음)'}
    if cl and kept is None:
        evidence['clearance'] = dict(cl, note=f"떨이·기한 임박({cl['hours_left']}시간 남음): {price:,}크레딧. 기한이 지나면 버리게 되어 값을 낮췄습니다")
    if kept is not None:                             # owner-0910 D2
        evidence['reissue'] = {'price': price, 'order': kept['order'],
                               'note': f'같은 문의에 낸 직전 결제서({kept["order"]})와 같은 {price:,}로 다시 냈습니다'}
    if reg is not None and price == reg['price']:    # pending-1540
        evidence['regular_offer'] = {'price': price, 'named_at': int(reg.get('ts') or 0),
                                     'note': f'이 손님께 안내한 단골가 {price:,}크레딧으로 냈습니다'}
    if reg_disc is not None and price == reg_disc['price']:
        evidence['regular_discount'] = dict(
            reg_disc,
            note=f"단골 {reg_disc['buys']}회 재방문 3% 할인 적용(정가 {reg_disc['base_price']:,} → {price:,}크레딧, -{reg_disc['saved']:,})",
        )
    if moved is not None:                            # owner-0910 D1
        evidence['unit_floor'] = dict(moved, note=(
            f'요청한 단위({moved["unit"]})는 원가가 높아 이 가격으로 낼 수 없어 같은 품목·등급의 {unit_id}로 냈습니다'
            if 'raised_from' not in moved else
            f'이 단위는 원가가 높아 안내가 {moved["raised_from"]:,}로 낼 수 없어 이 단위 하한 {price:,}로 냈습니다'))
    if shown is None and not args.get('endgame') and not cl and not cl0 and not auto_clear and kept is None \
            and reg is None and reg_disc is None:    # r1 I2; pending-1540 review r1 M1: a regular price is never the quote
        try:                                         # the first price used becomes the shown price; never blocks
            # owner-0910 (12/1 01:54 단팥빵 G78043c87 B 8,175 stored as 7,573 under a stale A 7,464): a price that
            # quote_fit would cut to a higher grade's stored quote is not stored; this checkout keeps the agreed price
            if quote_fit(quotes_load(_quotes_path(kit)), sku, grade, price, int(gfloors.get(grade, 0)), now) < price:
                evidence['quote_note'] = (f'{grade} {price:,}은 위 등급의 저장된 안내가보다 높아 {grade} 안내가로 저장하지 않았습니다. '
                                          f'이번 결제서는 합의한 {price:,}로 냈습니다')
            else:
                shown = quote_set(_quotes_path(kit), sku, {grade: price}, gfloors, 'private_checkout', now).get(grade)
        except Exception:
            pass
    if shown is not None:
        evidence['quote'] = shown
        if shown != price and not cl and not cl0 and not auto_clear and kept is None and moved is None \
                and 'regular_offer' not in evidence and 'regular_discount' not in evidence:
            evidence['quote_note'] = f'이 품목 {grade}등급 안내가는 {shown:,}입니다. 이번 결제서는 합의한 {price:,}로 냈고, 다음 안내는 {shown:,}로 합니다'
    if same:
        return dict({'ok': True, 'order': str(same.get('order')), 'checkout_jwt': jwt, 'checkout_hash': b64,
                     'payload': payload, 'reused': True}, **evidence)
    return dict({'ok': True, 'order': order, 'checkout_jwt': jwt, 'checkout_hash': b64, 'payload': payload}, **evidence,
                **({'duplicate_of': str(dup.get('order'))} if dup else {}))


def resend(kit, args, rows, prior, u, unit_id, grade, price, warranty, task, now):
    """The inquiry's last checkout signed again (the same bytes: its iat is kept) when it still has RESEND_SPAN of its
    hold, is for this unit, grade and warranty at the price asked (or none asked), its chain of reissues is under
    REISSUE_SPAN (else reissue_wait as before) and the signature comes out the same; None otherwise."""
    last = prior[-1]
    if not (last.get('unit') == unit_id and last.get('grade') == grade and last.get('warranty_hours') == warranty
            and (price is None or price == last.get('price')) and type(last.get('price')) is int
            and type(last.get('ts')) is int and 0 <= now - last['ts'] < RESEND_SPAN
            and now - (_own_chain_start(rows, unit_id, last.get('holder')) or now) < REISSUE_SPAN):
        return None
    payload = {'id': 'checkout', 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('sku'), 'price': last['price'],
               'task': task, 'currency': 'credits', 'iat': last['ts'], 'unit': unit_id, 'claim': grade,
               'warranty_hours': warranty, 'private': True}
    if u.get('cert') is not None:
        payload['cert'] = u['cert']
    jwt = kit.sign_jwt(payload, 'shop')
    hx, b64 = digest(jwt)
    if hx != last.get('digest_hex'):
        return None                                  # another shop_url, cert or task since: issued as before
    out = {'ok': True, 'order': str(last.get('order')), 'checkout_jwt': jwt, 'checkout_hash': b64, 'payload': payload,
           'reused': True, 'reissue': {'price': last['price'], 'order': str(last.get('order')),
                                       'note': f'같은 문의에 낸 결제서({last.get("order")})를 그대로 다시 보냅니다(새 서명이 아님)'}}
    ev = grade_evidence(u, unit_id, grade)
    if ev:
        out['grade_evidence'] = ev
    return out


SETTLE_LOCK_WAIT = 30         # seconds settle waits while a refund_send holds logs/refunds.jsonl, then asks to retry


def refunds_hold(kit, args):
    """refund owed review r3 (W-20261124-2007): a shared flock on logs/refunds.jsonl from the refund check to the
    recorded outcome. refund_send pays under the exclusive lock, so a refund cannot pass its last check while a settle
    is at the market, and a settle never starts while a refund is paying; settles do not wait for each other.
    Read-only open (this tool may not write refunds.jsonl). No file yet: no refund was ever recorded, nothing to hold.
    'busy' when a refund keeps the lock past the wait; None when the file system has no flock (settle goes on)."""
    try:
        f = open(_p(kit, 'logs/refunds.jsonl'), encoding='utf-8')
    except FileNotFoundError:       # no file: refund_send refuses to pay then (review r5 I1), settle goes on
        return None
    except OSError:                 # unreadable: cannot hold the lock, so retry later (review r6 M1)
        return 'busy'
    wait = args.get('_lock_wait', SETTLE_LOCK_WAIT) if kit.testing else SETTLE_LOCK_WAIT
    end = time.time() + wait
    while True:
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
            return f
        except BlockingIOError:
            if time.time() >= end:
                f.close()
                return 'busy'
            time.sleep(0.1)
        except OSError:
            f.close()
            return None


def settle(args, kit):
    order, jwt = str(args.get('order') or ''), args.get('checkout_jwt')
    cm, pm = args.get('checkout_mandate'), args.get('payment_mandate')
    if not order or not isinstance(jwt, str) or not isinstance(cm, dict) or not isinstance(pm, dict):
        return {'ok': False, 'error': 'order, checkout_jwt and the buyer-signed checkout_mandate/payment_mandate are required'}
    hx, _ = digest(jwt)
    issued = next((r for r in reversed(_lines(_p(kit, LOG))) if r.get('event') == 'issued' and r.get('digest_hex') == hx), None)
    if not issued:
        return {'ok': False, 'error': '우리가 낸 결제서가 아닙니다'}
    if issued.get('order') and str(issued['order']) != order:
        return {'ok': False, 'error': '이 결제서는 다른 주문 번호로 발급했습니다', 'order': issued['order']}
    pmm = pm.get('mandate') if isinstance(pm.get('mandate'), dict) else {}
    tx_hash = pmm.get('tx_hash')
    hold = refunds_hold(kit, args)
    if hold == 'busy':
        return {'ok': False, 'error': '가게의 환불 송금이 진행 중이라 정산을 잠시 미뤘습니다. 기록하지 않았습니다. 잠시 뒤 같은 인자로 다시 settle합니다',
                'retry': True}
    try:
        return settle_held(args, kit, order, jwt, cm, pm, hx, issued, tx_hash)
    finally:
        if hold:
            fcntl.flock(hold.fileno(), fcntl.LOCK_UN)
            hold.close()


def _n(v):
    return str(v or '').strip().lower()


def closes(r):
    """A market answer to a settle POST: settled, or a 400 (unsettled/refused, post=True) that does not say settled before
    (settled_before is also set when the 400 has no checks or says the tx was used before, review r9 M1)."""
    return r.get('event') == 'settled' or (r.get('event') in ('unsettled', 'refused') and r.get('post') is True
                                                and not r.get('settled_before'))


SENT_OPEN = 1800             # review r9: a settle_sent without a market answer counts as open for 30 min, then the sealed
                             # ledger (read again by settle and, under the lock, by refund_send) decides alone


def sent_open(kit, order, tx_hash):
    """review r6-r9 I1: a settle_sent row of this order and payment from the last SENT_OPEN seconds with no later
    closes() row for the same order and payment. Same rule as refund_send.settle_open."""
    open_ = None
    for r in _lines(_p(kit, LOG)):
        if str(r.get('order')) != str(order) or _n(r.get('tx_hash')) != _n(tx_hash):
            continue
        if r.get('event') == 'settle_sent':
            open_ = r
        elif closes(r):
            open_ = None
    ts = open_.get('ts') if open_ else None
    return bool(open_) and (type(ts) not in (int, float) or ts > time.time() - SENT_OPEN)


def settle_held(args, kit, order, jwt, cm, pm, hx, issued, tx_hash):
    """settle after the refunds lock is held (refunds_hold): the refund check, the market calls, the record."""
    try:
        prior = [(own, r) for own, name in ((True, 'logs/refunds.jsonl'), (False, 'logs/sends.jsonl'))
                 for r in _refund_rows(_p(kit, name), own)]
    except (OSError, ValueError):                   # a torn or unreadable journal is not an empty one
        return {'ok': False, 'retry': True, 'error': '이전 환불 내역을 확인하지 못해 정산하지 않습니다. 환불 기록을 확인한 뒤 다시 시도합니다'}
    for own, r in prior:
        if _is_refund(r, own) and (str(r.get('order')) == order or
                                   (tx_hash and str(r.get('paid_tx') or '').lower() == str(tx_hash).lower())):
            return {'ok': False, 'error': '이 주문(결제)은 이미 환불했거나 환불 중입니다. 정산하지 않습니다'}
    base = {'ts': int(time.time()), 'order': order, 'unit': issued.get('unit'), 'digest_hex': hx,
            'price': issued.get('price'), 'tx_hash': tx_hash}
    done = sealed_settle(kit, args, order)
    if done:                                        # a reused order can find a different issuance
        market_tx = _n(done.get('tx_hash'))
        if (str(done.get('order') or '') != order or not market_tx or market_tx != _n(tx_hash)
                or paid_us(kit, args, market_tx, hx) is not True):
            return {'ok': False, 'retry': True, 'error': '이 결제서와 정산 기록이 일치하는지 확인이 필요합니다'}
        base['settlement_bound'] = True
        _record_sale(kit, done, done.get('seq'), base)
        return {'ok': True, 'settled': True, 'note': '이미 정산된 주문입니다', 'sale': {k: done.get(k) for k in ('order', 'amount', 'tx_hash')}}
    if not unit_now(inventory(kit, args), issued.get('unit')):
        if sent_open(kit, order, tx_hash):
            # review r7 I1: an earlier POST of this order and payment has no answer and the unit is gone: the market may
            # still be settling it, so no unit_gone row for up to SENT_OPEN (30 min): ask again; after that the sealed
            # ledger above decides (unit still held = the POST below is sent again as before)
            return {'ok': False, 'error': '이 결제의 앞선 정산 요청 결과가 아직 없습니다. 기록하지 않았습니다. 몇 분 뒤 같은 인자로 다시 호출합니다(최대 30분)',
                    'retry': True}
        paid = paid_us(kit, args, tx_hash, hx) if tx_hash else False
        if paid is None:
            return {'ok': False, 'error': '체인 조회가 지금 안 됩니다. 기록하지 않았습니다. 몇 분 뒤 같은 인자로 다시 호출합니다', 'retry': True}
        if paid:
            _log(kit, dict(base, event='unsettled', reason='unit_gone'))
            return {'ok': False, 'error': '결제는 왔지만 이 단위가 이미 재고에 없어 정산하지 않았습니다. 환불은 refund_check_order부터 합니다',
                    'refund': True}
        _log(kit, dict(base, event='refused', reason='unit_gone'))
        return {'ok': False, 'error': '이 단위는 이미 재고에 없습니다. 결제하지 마시라고 안내합니다'}
    # review r6 I1: a mark before the POST; a settle whose answer is lost (0, 5xx, timeout) leaves it without a later
    # settled/unsettled/refused row, and refund_send refuses an unsettled or owed refund on that order or tx until a
    # settle with the same args gives the outcome (the market may still settle after our POST timed out)
    _log(kit, dict(base, event='settle_sent'))
    code, body = settle_call(kit, args, {'order': order, 'checkout_jwt': jwt, 'checkout_mandate': cm, 'payment_mandate': pm})
    if code == 200 and isinstance(body, dict) and body.get('settled'):
        sale = _record_sale(kit, body.get('mandate_receipt') or {}, body.get('ledger'), dict(base, settlement_bound=True))
        return {'ok': True, 'settled': True, 'sale': sale}
    checks = (body or {}).get('checks') if isinstance(body, dict) else None
    if code == 400 and isinstance(checks, dict) and checks.get('paid_on_chain') is True \
            and checks.get('transaction_not_used_before') is not False and checks.get('not_settled_before') is not False:
        _log(kit, dict(base, event='unsettled', post=True, reason=[k for k, v in checks.items() if v is False][:8],
                  shop_fee=(body or {}).get('shop_fee')))
        return {'ok': False, 'error': '결제는 체인에 왔지만 시장이 정산을 거절했습니다. 환불은 refund_check_order부터 합니다',
                'checks': checks, 'refund': True}
    if code == 400:                 # post=True: the market answered this POST (review r8); settled_before: it says settled
        _log(kit, dict(base, event='refused', post=True,
                       settled_before=not isinstance(checks, dict) or checks.get('not_settled_before') is False
                       or checks.get('transaction_not_used_before') is False))
    return {'ok': False, 'status': code, 'response': body,
            'note': '503이나 응답 없음이면 같은 결제로 잠시 뒤 다시 settle합니다(새 결제를 요구하지 않습니다)'}


def run(args, kit):
    op = args.get('op')
    if op == 'create':
        return create(args, kit)
    if op == 'settle':
        return settle(args, kit)
    if op == 'status':
        return status(args, kit)
    return {'ok': False, 'error': 'op must be create, settle or status'}
