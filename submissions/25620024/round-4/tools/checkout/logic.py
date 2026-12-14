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
def taken_by_others(rows, me, now):
    """Units with a live reservation made for someone else. rows: book lines (dicts); me: this customer's name."""
    who = {r.get('quote_id'): r.get('from') for r in rows if r.get('type') == 'quote'}
    return {str(r.get('unit')) for r in rows if r.get('type') == 'reservation' and r.get('reserved_until', 0) > now and (who.get(r.get('quote_id')) or r.get('from')) != me}


assert taken_by_others([{'type': 'quote', 'quote_id': 'q1', 'from': 'a'}, {'type': 'reservation', 'quote_id': 'q1', 'unit': 'u1', 'reserved_until': 9},
                        {'type': 'quote', 'quote_id': 'q2', 'from': 'b'}, {'type': 'reservation', 'quote_id': 'q2', 'unit': 'u2', 'reserved_until': 9},
                        {'type': 'reservation', 'quote_id': 'q3', 'unit': 'u3', 'reserved_until': 1}], 'b', 5) == {'u1'}
assert taken_by_others([{'type': 'reservation', 'quote_id': 'h1', 'unit': 'u4', 'reserved_until': 9, 'from': 'a', 'hold': 'bulk'}], 'b', 5) == {'u4'}
assert taken_by_others([{'type': 'reservation', 'quote_id': 'h1', 'unit': 'u4', 'reserved_until': 9, 'from': 'a', 'hold': 'bulk'}], 'a', 5) == set()


def quote(c):
    """11-30 00:24:16-17: three customers asking at once were quoted the same rice unit (each answer read the book before
    the others wrote their reservation); two paid and the market refused the sale. The reservation is now taken under a
    lock on data/book.jsonl itself (the one file this tool may write): the book is read again inside it and a unit someone else holds is swapped for a free unit of
    the same line, or the line is dropped and named as just sold. The lock covers only this step, not the model call."""
    if c.get('dry'): return _quote(c)
    # 12-01 (owner via diagnosis, 61 a day): 'tell me first, no checkout yet' gets the terms only: nothing reserved, nothing signed
    if c.get('hold_checkout') and c.get('hold_bulk'):
        hold_units(c)                                    # 13주차 3): the bulk unit is kept for this customer while we ask
    if c.get('hold_checkout'):
        c['dry'] = True
        try: _quote(c)
        finally: c['dry'] = False
        for o in c.get('options') or []: o['checkout_jwt'] = None
        return None
    with open('data/book.jsonl', 'a') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            try: rows = [json.loads(l) for l in open('data/book.jsonl', encoding='utf-8').readlines()[-3000:] if '"reservation"' in l or '"quote"' in l]
            except Exception: rows = []
            taken = taken_by_others(rows, (c.get('args') or {}).get('claimed_from'), c['now'])
            keep, used = [], set()
            for ln, u in c['picks']:
                if str(u['unit']) in taken or str(u['unit']) in used:
                    u = swapped(ln['units'][0], next((x for x in ln['units'] if str(x['unit']) not in taken and str(x['unit']) not in used), None))
                    if u is None:
                        c['missing'] = list(c.get('missing') or []) + [str(ln['name'])[:30]]
                        continue
                keep.append((ln, u)); used.add(str(u['unit']))
            c['picks'] = keep
            return _quote(c)
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def swapped(first, new):
    """12-06 19:32 (신진영-41e8): the posted unit (the line's first, the shelf post's price) was held by another customer, the
    next unit cost more. The replacement carries the posted price so the answer can say why."""
    return dict(new, repriced=int(first['price'])) if new is not None and int(new['price']) > int(first['price']) else new


assert swapped({'price': 3027}, {'price': 3157, 'unit': 'b'})['repriced'] == 3027 and 'repriced' not in swapped({'price': 3027}, {'price': 3027, 'unit': 'b'})
assert swapped({'price': 3027}, None) is None


def hold_units(c):
    """13주차 3) (owner '6개 모두 수행'): while a bulk pack waits for 'yes', its unit is reserved for this customer for 300 s (a
    quote's own reservation, no longer); nothing is signed. 'Yes' within it gets this unit (taken_by_others skips their own
    hold); after it the unit is free again. Under the same book lock as quote(), with the same swap of a unit someone holds."""
    me, now = (c.get('args') or {}).get('claimed_from'), c['now']
    if not me: return
    with open('data/book.jsonl', 'a') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            try: rows = [json.loads(l) for l in open('data/book.jsonl', encoding='utf-8').readlines()[-3000:] if '"reservation"' in l or '"quote"' in l]
            except Exception: rows = []
            taken = taken_by_others(rows, me, now)
            keep = []
            for ln, u in c['picks']:
                if str(u['unit']) in taken:
                    u = swapped(ln['units'][0], next((x for x in ln['units'] if str(x['unit']) not in taken), None))
                    if u is None:
                        c['missing'] = list(c.get('missing') or []) + [str(ln['name'])[:30]]; continue
                keep.append((ln, u))
            c['picks'] = keep
            for ln, u in keep[:1]:                       # the first pick is the one the answer asks about
                lk.write(json.dumps({'type': 'reservation', 'quote_id': f'h{now}{str(u["unit"])[-6:]}', 'unit': u['unit'], 'reserved_until': now + 300,
                                     'from': me, 'hold': 'bulk', 'sku': ln['sku'], 'ts': now}, ensure_ascii=False) + '\n')
            lk.flush()
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def _quote(c):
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
               'ref': u['ref'], 'cost': u.get('cost'), 'below_cost': bool(u.get('cost') and price < u['cost']), 'hours_left': u.get('hours'), 'promo': took['promo'], 'coupon': took.get('coupon', 0), 'nth': c['nth'], 'haggle_pct': c['pct'], 'from': args.get('claimed_from'), 'task': args.get('task_id')})
            w({'type': 'reservation', 'quote_id': q, 'unit': u['unit'], 'reserved_until': now + 300})
            if u['hold']: w({'type': 'price_hold', 'sku': ln['sku'], 'unit': u['unit'], 'grade': ln['grade'], 'ref': u['ref'], 'price': price, 'ts': now})
            jwt = None if k else 'DRY-RUN' if dry else kit.sign_jwt(
                {'id': q, 'shop': '아마-ZONE', 'shop_url': kit.shop_url, 'item': ln['sku'], 'price': price, 'task': q, 'currency': 'credits',
                 'iat': now, 'unit': u['unit'], 'claim': ln['grade'], 'warranty_hours': warranty(u)}, 'shop')
            # 11-29: the checkout as issued, so HQ can verify its signature against the shop's wallet (hq/lifeline.py b)
            if jwt and not dry: w({'type': 'jwt', 'quote_id': q, 'ts': now, 'jwt': jwt})
            options.append({'checkout_jwt': jwt, 'quote_id': q, 'item': ln['sku'], 'name': ln['name'], 'unit': u['unit'], 'price': price,
                            'claim': ln['grade'], 'hours_left': u['hours'], 'expires_at': now + 300, 'promo': took['promo'], 'regular': took['regular'], 'repriced': u.get('repriced'),
                            'warranty_hours': warranty(u), 'grade_note': '등급은 결제서(claim)에 적혀 있고 시장이 정산할 때 확인해 기록합니다.'})
            body.append('- ' + quote_line(c, k, ln, u, price, took))
            if took['event']: any_event.append(1)
        if c['pct'] and picks: w({'type': 'haggle', 'task': args.get('task_id'), 'pct': c['pct'], 'ts': now})
    c['options'], c['body'], c['any_event'] = options, body, any_event


def run(args, kit):
    return {'ok': True, 'tool': 'checkout', 'has': ['quote']}

