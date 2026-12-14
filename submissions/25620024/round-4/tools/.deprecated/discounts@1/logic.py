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
def price_of(c, k, u):
    """Pick number k (unit u) for the answer c -> (price, which discounts took hold). Never under the unit's floor; a
    clearance unit gets no regular or event discount; the opening promo is for the first pick only."""
    price, first = u['price'], (k == 0)
    if c['promo'] and first: price = promo_price(price, u['floor'], c['settled'])
    took = {'promo': bool(c['promo'] and first and price < u['price']), 'haggle': bool(c['pct']), 'regular': False, 'event': False}
    if c['pct']: price = haggle_price(price, u['floor'], c['pct'])
    for key, pct in (('regular', c['rpct']), ('event', c['epct'])):
        if pct and not u.get('clear'):
            was, price = price, max(u['floor'], int(price * (1 - pct / 100)))
            took[key] = price < was
    return int(price), took


def run(args, kit):
    return {'ok': True, 'tool': 'discounts', 'has': ['price_of']}
