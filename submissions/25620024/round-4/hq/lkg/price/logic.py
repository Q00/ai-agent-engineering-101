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


# 12-09 owner '승인' (hq/closeout_plan.md): the 12-14 close. One schedule file, data/closeout.json; every reader computes the stage from the clock.
def closeout_cfg(path='data/closeout.json'):
    try: return json.load(open(path, encoding='utf-8'))
    except Exception: return {}


def closeout_stage(cfg, now):
    st = {'buy': 'normal', 'factor': 1.0, 'quotes': True, 'cap_ratio': 0.7, 'end': None}
    if not cfg.get('enabled'): return st
    t = cfg.get('at') or {}
    st['buy'] = 'stop' if now >= t.get('buy_stop', 9e18) else 'cap' if now >= t.get('buy_cap', 9e18) else 'normal'
    for ts, f in cfg.get('markdown') or []:
        if now >= ts: st['factor'] = float(f)
    st['quotes'] = now < t.get('quote_stop', 9e18); st['cap_ratio'] = float(cfg.get('cap_ratio', 0.7)); st['end'] = t.get('end')
    return st


def closeout_floor(cost):
    """Never under what the unit cost us: cost + a qty-1 transfer's 420 and 1%, and the sale's 210 gas and 1% fee."""
    return math.ceil((cost * 1.01 + 420 + 210) / .99)


def closeout_markdown(price, cost, factor):
    if factor >= 1 or not cost: return price
    return min(price, max(closeout_floor(cost), int(price * factor)))


_cc = {'enabled': True, 'at': {'buy_cap': 100, 'buy_stop': 200, 'quote_stop': 300, 'end': 400}, 'markdown': [[150, 0.95], [250, 0.85]]}
assert closeout_stage(_cc, 50) == {'buy': 'normal', 'factor': 1.0, 'quotes': True, 'cap_ratio': 0.7, 'end': 400}
assert closeout_stage(_cc, 160)['buy'] == 'cap' and closeout_stage(_cc, 160)['factor'] == 0.95 and closeout_stage(_cc, 260)['factor'] == 0.85
assert closeout_stage(_cc, 210)['buy'] == 'stop' and not closeout_stage(_cc, 300)['quotes'] and closeout_stage({}, 999)['quotes']
assert closeout_markdown(10000, 5000, 0.85) == 8500 and closeout_markdown(6000, 5000, 0.85) == closeout_floor(5000) == 5738
assert closeout_markdown(5000, 5000, 0.9) == 5000 and closeout_markdown(7000, 5000, 1.0) == 7000   # never raised, never under cost while above it


def run(args, kit):
    """{listed, cost, grade, sku?} -> the floor and the price the shop would quote now."""
    listed, cost, g = int(args.get('listed', 0)), int(args.get('cost', 0)), str(args.get('grade', 'B')).upper()
    if not listed or not cost or g not in ('A', 'B', 'C'): return {'ok': False, 'error': 'listed, cost, grade'}
    now, rr = int(time.time()), ratios()
    floor = min(listed, math.ceil((cost * 1.10 + 210 + GAS_SHARE) / .99))
    ref = dyn_ref(load_prices(), str(args.get('sku', '')), g, rr, now)
    price, hold = dyn_price(listed, floor, int(listed * rr[g]), ref)
    return {'ok': True, 'floor': floor, 'market_ref': ref, 'price': price, 'held_at_floor': hold}
