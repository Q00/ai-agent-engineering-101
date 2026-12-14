"""checkout (세일즈): turns picks into quotes: a 5-minute reservation, the books, and one short signed checkout an answer.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_checkout = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


_need('discounts', 'quoteline', 'shelf')
def quote(c):
    """Step 2 of an answer. One checkout an answer: a customer who must choose among several copies one, and a copied
    checkout breaks its signature. The other picks are held and get theirs when asked for by name."""
    picks, kit, args, now, dry = c['picks'], c['kit'], c['args'], c['now'], c['dry']
    options, body, any_event = [], [], []
    with (io.StringIO() if dry else open('data/book.jsonl', 'a', encoding='utf-8')) as f:
        w = lambda rec: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
        for k, (ln, u) in enumerate(picks):
            price, took = price_of(c, k, u)
            q = f'q{now}{u["unit"][-6:]}'                 # short ids keep the checkout short
            w({'type': 'quote', 'ts': now, 'quote_id': q, 'sku': ln['sku'], 'unit': u['unit'], 'price': price, 'expires_at': now + 300,
               'ref': u['ref'], 'cost': u.get('cost'), 'below_cost': bool(u.get('cost') and price < u['cost']), 'hours_left': u.get('hours'), 'promo': took['promo'], 'nth': c['nth'], 'haggle_pct': c['pct'], 'from': args.get('claimed_from'), 'task': args.get('task_id')})
            w({'type': 'reservation', 'quote_id': q, 'unit': u['unit'], 'reserved_until': now + 300})
            if u['hold']: w({'type': 'price_hold', 'sku': ln['sku'], 'unit': u['unit'], 'grade': ln['grade'], 'ref': u['ref'], 'price': price, 'ts': now})
            jwt = None if k else 'DRY-RUN' if dry else kit.sign_jwt(
                {'id': q, 'shop': '아마-ZONE', 'shop_url': kit.shop_url, 'item': ln['sku'], 'price': price, 'task': q, 'currency': 'credits',
                 'iat': now, 'unit': u['unit'], 'claim': ln['grade'], 'warranty_hours': warranty(u)}, 'shop')
            # 11-29: the checkout as issued, so HQ can verify its signature against the shop's wallet (hq/lifeline.py b)
            if jwt and not dry: w({'type': 'jwt', 'quote_id': q, 'ts': now, 'jwt': jwt})
            options.append({'checkout_jwt': jwt, 'quote_id': q, 'item': ln['sku'], 'name': ln['name'], 'unit': u['unit'], 'price': price,
                            'claim': ln['grade'], 'hours_left': u['hours'], 'expires_at': now + 300, 'promo': took['promo'],
                            'warranty_hours': warranty(u), 'grade_note': '등급은 결제서(claim)에 적혀 있고 시장이 정산할 때 확인해 기록합니다.'})
            body.append('- ' + quote_line(c, k, ln, u, price, took))
            if took['event']: any_event.append(1)
        if c['pct'] and picks: w({'type': 'haggle', 'task': args.get('task_id'), 'pct': c['pct'], 'ts': now})
    c['options'], c['body'], c['any_event'] = options, body, any_event


def run(args, kit):
    return {'ok': True, 'tool': 'checkout', 'has': ['quote']}
