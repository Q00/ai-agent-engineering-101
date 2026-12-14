"""pricing (재경 정책 집행): what a unit may cost a customer. The floor (cost + 10% + fee + gas), the market price
(3% under the same-grade median from data/prices.json), opening promo, haggle cap, clearance under 12 h of shelf
life, payday / market day, and the shelf: the sellable stock as lines, one per SKU and grade. Numbers only; no words.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx

_M_pricing = True
globals().setdefault('TESTING', [False])               # set by shopagent.run(): a test must not leave records that look like customers


def _need(*mods):
    """Other tools this one builds on, read from tools/<name>/logic.py into this namespace (once)."""
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())



GAS_SHARE = 103                                          # a supply transfer costs about 205 credits of gas; we buy 2 units at a time


def promo_price(price, floor, settled):
    if settled is None: return price
    if settled + 1 in (1, 10, 20, 30): return max(floor, int(price * 0.9))
    return price


def haggle_price(price, floor, pct):
    """A haggle is at most 5% and never below the floor."""
    try: pct = max(0.0, min(5.0, float(pct or 0)))
    except Exception: pct = 0.0
    return max(floor, int(price * (1 - pct / 100)))


def exp_epoch(v):
    try: return float(v)
    except Exception: pass
    try: return datetime.datetime.fromisoformat(str(v).replace('Z', '+00:00')).timestamp()
    except Exception: return None


def ratios():
    d = {'A': .85, 'B': .73, 'C': .58}
    try:
        x = json.load(open('policy.json', encoding='utf-8')).get('price', {}).get('grade_ratio_of_list', {})
        for k in d:
            if k in x: d[k] = float(x[k])
    except Exception:
        pass
    return d


def load_prices():
    try: return json.load(open('data/prices.json', encoding='utf-8'))
    except Exception: return {}


def dyn_ref(pr, sku, g, rr, now):
    try:
        up = exp_epoch(pr.get('updated_at'))
        if up is None or now - up > 3600: return None
        s = pr['skus'][sku]
    except Exception:
        return None
    e = s.get(g)
    try:
        if isinstance(e, dict) and e.get('median'): return float(e['median'])
        c = [float(v['median']) / rr[k] * rr[g] for k, v in s.items() if k in rr and isinstance(v, dict) and v.get('median')]
        return min(c) if c else None
    except Exception:
        return None


def dyn_price(listed, floor, base, ref):
    if ref is None: return min(listed, max(floor, base)), False
    t = int(ref * 0.97)                                  # 3% under the market median of the same grade (policy v5; was 1% under the minimum)
    return min(listed, max(floor, t)), t < floor


def town_event(kit):
    """The customers' calendar (one real hour is one of their days): payday every 30th day, market day every 5th.
    Policy v7: 5% off on payday, 3% on market day, 7% when both. Returns (percent, label)."""
    now, v = time.time(), None
    try:
        c = json.load(open('data/village_cache.json', encoding='utf-8'))
        if int(now // 3600) == c.get('day') and now - c.get('at', 0) < 600 and not TESTING[0]: v = c['v']   # the day is one real hour
    except Exception:
        pass
    try:
        if v is None:
            v = httpx.get(kit.market.rstrip('/') + '/api/village', timeout=5).json()
            if not TESTING[0]:
                with open('data/village_cache.json', 'w', encoding='utf-8') as f:
                    f.write(json.dumps({'day': int(now // 3600), 'at': now, 'v': {'payday': v.get('payday'), 'market_day': v.get('market_day')}}))
        pay, mkt = bool(v.get('payday')), bool(v.get('market_day'))
    except Exception:
        return 0, ''
    return (7, '월급날·장날') if pay and mkt else (5, '월급날') if pay else (3, '장날') if mkt else (0, '')


def shelf(inv, used, now):
    """The sellable stock as lines for the clerk: one line per SKU and grade, with every free unit behind it."""
    rr, pr, lines = ratios(), load_prices(), {}
    for u in inv:
        unit, g = str(u.get('unit', '')), str(u.get('grade', '')).upper()
        if not unit or unit in used or g not in ('A', 'B', 'C'): continue
        try: cost, listed = int(float(u['cost'])), int(float(u['list_price']))
        except Exception: continue
        ep = exp_epoch(u.get('expires_at'))
        if ep is not None and ep <= now: continue
        floor = min(listed, math.ceil((cost * 1.10 + 210 + GAS_SHARE) / .99))   # cost + 10% + fee + gas; never above list
        sku = str(u.get('sku', ''))
        ref = dyn_ref(pr, sku, g, rr, now)
        price, hold = dyn_price(listed, floor, int(listed * rr[g]), ref)
        hours = None if ep is None else max(0, int((ep - now) / 3600))
        clear = hours is not None and hours < 12          # clearance (policy v5): an expired unit loses all of its cost
        if clear:
            floor = max(1000, int(cost * (0.7 if hours >= 6 else 0.5)))
            price = min(price, floor)
        ln = lines.setdefault((sku, g), {'sku': sku, 'name': str(u.get('name', sku)), 'grade': g, 'units': []})
        ln['units'].append({'unit': unit, 'price': price, 'floor': floor, 'hours': hours, 'hold': hold, 'ref': ref,
                            'cert': u.get('cert'), 'clear': clear})
    out = []
    for i, ln in enumerate(sorted(lines.values(), key=lambda x: (x['name'], x['grade']))):
        ln['units'].sort(key=lambda x: (x['price'], -(x['hours'] or 0)))
        ln['id'] = f'i{i + 1}'
        out.append(ln)
    return out


def for_clerk(lines):
    rows = []
    for ln in lines:
        u = ln['units'][0]
        row = {'id': ln['id'], 'name': ln['name'], 'grade': ln['grade'], 'hours_left': u['hours'], 'price': u['price'],
               'count': len(ln['units'])}
        if ln['grade'] == 'C': row['c'] = True
        if u.get('clear'): row['clearance'] = True
        rows.append(row)
    return rows


def warranty(u):
    """Hours we stand behind a food unit after the sale: a day, or what is left of its shelf life if that is less.
    (Three customers on 11-25 would not buy with 'warranty 0' and a certificate whose grade field is empty: the market
    leaves it empty for food, so the certificate is no longer sent; the grade is in the checkout's claim.)"""
    h = u.get('hours')
    return 0 if h is None else int(max(0, min(24, h)))


def run(args, kit):
    """Ask what a unit would cost: {listed, cost, grade, sku?} -> floor and price as the shop would quote them now."""
    listed, cost, g = int(args.get('listed', 0)), int(args.get('cost', 0)), str(args.get('grade', 'B')).upper()
    if not listed or not cost or g not in ('A', 'B', 'C'): return {'ok': False, 'error': 'listed, cost, grade(A|B|C) are required'}
    now, rr = int(time.time()), ratios()
    floor = min(listed, math.ceil((cost * 1.10 + 210 + GAS_SHARE) / .99))
    ref = dyn_ref(load_prices(), str(args.get('sku', '')), g, rr, now)
    price, hold = dyn_price(listed, floor, int(listed * rr[g]), ref)
    return {'ok': True, 'floor': floor, 'market_ref': ref, 'price': price, 'held_at_floor': hold}
