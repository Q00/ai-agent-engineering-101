"""price (재경): what a unit may cost: floor, market price, promo, haggle cap.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_price = True
globals().setdefault('TESTING', [False])


def _need(*mods):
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


_RS = [0.0, 0.97]
def ref_share():
    """Our price as a share of the market median of the same grade (policy.price.ref_share), read at most once a minute."""
    if time.time() - _RS[0] > 60:
        try: _RS[1] = float(json.load(open('policy.json', encoding='utf-8')).get('price', {}).get('ref_share', 0.97))
        except Exception: pass
        _RS[0] = time.time()
    return _RS[1]


def dyn_price(listed, floor, base, ref):
    if ref is None: return min(listed, max(floor, base)), False
    t = int(ref * ref_share())                           # policy.price.ref_share: 1.00 since 11-29 20:05 (owner, PRICE-1Z9), 0.97 before
    return min(listed, max(floor, t)), t < floor


def run(args, kit):
    """{listed, cost, grade, sku?} -> the floor and the price the shop would quote now."""
    listed, cost, g = int(args.get('listed', 0)), int(args.get('cost', 0)), str(args.get('grade', 'B')).upper()
    if not listed or not cost or g not in ('A', 'B', 'C'): return {'ok': False, 'error': 'listed, cost, grade'}
    now, rr = int(time.time()), ratios()
    floor = min(listed, math.ceil((cost * 1.10 + 210 + GAS_SHARE) / .99))
    ref = dyn_ref(load_prices(), str(args.get('sku', '')), g, rr, now)
    price, hold = dyn_price(listed, floor, int(listed * rr[g]), ref)
    return {'ok': True, 'floor': floor, 'market_ref': ref, 'price': price, 'held_at_floor': hold}
