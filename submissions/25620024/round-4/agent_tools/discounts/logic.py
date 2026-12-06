"""discounts (재경): the price of one pick for this customer: opening promo, haggle, regular, payday / market day.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_discounts = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


_need('price')
BUNDLE_PCT, BUNDLE_MIN, BUNDLE_HOURS = 15, 30, 24


def bundle_ok(name, now):
    """Owner 11-27: who just bought an A/B unit may take one C unit cheaper. 'Just bought' is the market's ledger
    (data/settle_state.json), never the customer's word: an A/B sale to this name in the last 30 minutes and no C sale
    to them after it. The shop cannot write to a customer first, so the offer stands in the A/B quote and the customer
    asks for the C unit after paying."""
    try: sales = json.load(open('data/settle_state.json', encoding='utf-8')).get('sales', [])
    except Exception: return False
    mine = [x for x in sales if name and x.get('buyer') == name and now - float(x.get('ts') or 0) < BUNDLE_MIN * 60]
    ab = [float(x['ts']) for x in mine if x.get('grade') in ('A', 'B')]
    return bool(ab) and not any(x.get('grade') == 'C' and float(x['ts']) > max(ab) for x in mine)


def bundle_price(u):
    """The C price for who bought A/B: 15% off, never under the unit's floor (55-70% of cost, shelf v3)."""
    return max(int(u['floor']), int(u['price'] * (1 - BUNDLE_PCT / 100)))


COUPON_DAYS = 7


def open_coupon(who, sku, now, notes, quotes, price=None):
    """12-04 (owner '불만이 있는 고객은 … 다른 상품 구매시 그 차액만큼 할인쿠폰'): the customer's open coupon for this sku, or 0.
    notes: their care notes; quotes: book quote rows. Open = issued in the last 7 days, for another product than the one
    complained of, and no quote of ours to them has carried it since (used once the checkout goes out)."""
    cs = [n for n in notes if n.get('kind') == 'coupon' and now - float(n.get('ts') or 0) < COUPON_DAYS * 86400]
    if not cs: return 0
    n = max(cs, key=lambda x: float(x.get('ts') or 0))
    if n.get('from_sku') == sku: return 0
    if any(q.get('from') == who and float(q.get('coupon') or 0) > 0 and float(q.get('ts') or 0) > float(n.get('ts') or 0) for q in quotes): return 0
    if n.get('pct') and price: return min(int(n.get('amount') or 0), int(float(price) * float(n['pct']) / 100))   # 12-06 late-refund apology: 5%, cap amount
    return int(n.get('amount') or 0)


_N = [{'kind': 'coupon', 'ts': 100, 'amount': 556, 'from_sku': 'doen'}]
assert open_coupon('p', 'egg', 200, _N, []) == 556 and open_coupon('p', 'doen', 200, _N, []) == 0               # another product only
assert open_coupon('p', 'egg', 200, _N, [{'from': 'p', 'coupon': 556, 'ts': 150}]) == 0                         # once
assert open_coupon('p', 'egg', 100 + 8 * 86400, _N, []) == 0 and open_coupon('p', 'egg', 200, [], []) == 0     # 7 days
_P = [{'kind': 'coupon', 'ts': 100, 'amount': 2000, 'pct': 5, 'from_sku': ''}]
assert open_coupon('p', 'egg', 200, _P, [], 14000) == 700 and open_coupon('p', 'egg', 200, _P, [], 60000) == 2000   # 5%, at most 2,000


def coupon_of(c, ln, price=None):
    """open_coupon for this answer, from data/care.json and the book's quote lines (no file: 0)."""
    who = (c.get('args') or {}).get('claimed_from')
    if not who: return 0
    try: notes = json.load(open('data/care.json', encoding='utf-8')).get(str(who)) or []
    except Exception: notes = []
    if not any(n.get('kind') == 'coupon' for n in notes): return 0
    try: quotes = [json.loads(l) for l in open('data/book.jsonl', encoding='utf-8').readlines()[-4000:] if '"coupon"' in l and '"quote"' in l]
    except Exception: quotes = []
    return open_coupon(who, ln.get('sku'), c.get('now') or time.time(), notes, quotes, price)


def price_of(c, k, u):
    """Pick number k (unit u) for the answer c -> (price, which discounts took hold). Never under the unit's floor; a
    clearance unit gets no regular or event discount; the opening promo is for the first pick only."""
    price, first = u['price'], (k == 0)
    if c['promo'] and first: price = promo_price(price, u['floor'], c['settled'])
    took = {'promo': bool(c['promo'] and first and price < u['price']), 'haggle': False, 'regular': False, 'event': False, 'bundle': False, 'coupon': 0}
    ln = c['picks'][k][0] if len(c.get('picks') or []) > k else {}
    if first and ln.get('grade') == 'C' and not u.get('clear') and (u.get('hours') or 0) >= BUNDLE_HOURS \
            and bundle_ok((c.get('args') or {}).get('claimed_from'), c.get('now') or time.time()):
        price = min(price, bundle_price(u)); took['bundle'] = price < u['price']
    if c['pct']:   # 12-01 김진원-cca4: said '흥정 5% 적용' at the floor price, the checkout was unchanged and the sale was lost
        was, price = price, haggle_price(price, u['floor'], c['pct']); took['haggle'] = price < was
    for key, pct in (('regular', c['rpct']), ('event', c['epct'])):
        if pct and not u.get('clear'):
            was, price = price, max(u['floor'], int(price * (1 - pct / 100)))
            took[key] = price < was
    if first and not u.get('clear'):                   # 12-04: the price-gap coupon, the first pick only, never under the floor
        amt = coupon_of(c, ln, price)
        if amt:
            was, price = price, max(int(u['floor']), int(price) - amt)
            took['coupon'] = int(was - price)
    return int(price), took


def run(args, kit):
    return {'ok': True, 'tool': 'discounts', 'has': ['price_of']}
