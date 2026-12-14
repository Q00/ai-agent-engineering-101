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


def price_of(c, k, u):
    """Pick number k (unit u) for the answer c -> (price, which discounts took hold). Never under the unit's floor; a
    clearance unit gets no regular or event discount; the opening promo is for the first pick only."""
    price, first = u['price'], (k == 0)
    if c['promo'] and first: price = promo_price(price, u['floor'], c['settled'])
    took = {'promo': bool(c['promo'] and first and price < u['price']), 'haggle': False, 'regular': False, 'event': False, 'bundle': False}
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
    return int(price), took


def run(args, kit):
    return {'ok': True, 'tool': 'discounts', 'has': ['price_of']}
