import time, json, os, re

_CATMAP = {'t': 0, 'm': {}}
SKU_CAP = {'G02f9f99c': 0.70}


def _g(d, path, default):
    try:
        for k in path:
            d = d[k]
        return float(d)
    except Exception:
        return default


def pr_net(p):
    return p - p // 100 - 210


def pr_floor(cost, margin, any_money=False):
    need = 1 if any_money else int(float(cost) * margin) + 1
    lo, hi = 0, 10 ** 8
    while lo < hi:
        mid = (lo + hi) // 2
        if pr_net(mid) >= need:
            hi = mid
        else:
            lo = mid + 1
    return ((lo + 9) // 10) * 10


def pr_left_hours(unit, now=None):
    now = now or time.time()
    try:
        return (float(unit.get('expires_at')) - now) / 3600.0
    except Exception:
        return None


def pr_ts(v):
    try:
        return float(v)
    except Exception:
        pass
    try:
        from datetime import datetime
        return datetime.fromisoformat(str(v).replace('Z', '+00:00')).timestamp()
    except Exception:
        return None


def pr_stale(unit, P, now):
    t = pr_ts(unit.get('supplied_at'))
    if t is None:
        return 0.0
    age = (now - t) / 3600.0
    if age > 48:
        return _g(P, ['stale', 'h48'], -0.20)
    if age > 24:
        return _g(P, ['stale', 'h24'], -0.10)
    return 0.0


def pr_skucap(sku, P):
    caps = dict(SKU_CAP)
    try:
        c = (P.get('price') or {}).get('sku_cap')
        if isinstance(c, dict):
            caps.update(c)
    except Exception:
        pass
    try:
        return float(caps[sku]) if sku in caps else None
    except Exception:
        return None


def pr_leaf(cat):
    s = str(cat or '')
    for sep in ['>', '|']:
        if sep in s:
            s = s.split(sep)[-1]
    return re.sub(r'\([^)]*\)', '', s).strip()


def _catmap():
    try:
        if time.time() - _CATMAP['t'] > 600:
            _CATMAP['t'] = time.time()
            if os.path.exists('state/a2a_cat.json'):
                with open('state/a2a_cat.json', encoding='utf-8') as f:
                    d = json.load(f)
                if isinstance(d, dict):
                    _CATMAP['m'] = d.get('m', d) if isinstance(d.get('m', d), dict) else {}
    except Exception:
        pass
    return _CATMAP['m']


def pr_cat(unit):
    c = unit.get('category')
    if not c:
        try:
            c = _catmap().get(unit.get('sku'))
        except Exception:
            c = None
    return pr_leaf(c)


def pr_adj(unit, P):
    cat = pr_cat(unit)
    a = 0.0
    try:
        adj = (P.get('price') or {}).get('adj') or {}
        if cat and cat in adj:
            a = float(adj[cat])
        elif cat:
            for k, v in adj.items():
                if pr_leaf(k) == cat:
                    a = float(v)
                    break
    except Exception:
        a = 0.0
    return max(-0.15, min(0.15, a)), cat


def pr_quote(unit, shelf_map, arm, params, now=None):
    now = now or time.time()
    P = params if isinstance(params, dict) else {}
    lp = int(unit.get('list_price') or 0)
    cost = float(unit.get('cost') or 0)
    grade = str(unit.get('grade') or 'B')[:1].upper()
    kind = str(unit.get('kind') or '')
    left = pr_left_hours(unit, now) if unit.get('expires_at') else None
    try:
        shelf = float((shelf_map or {}).get(unit.get('sku')))
    except Exception:
        shelf = None
    is_goods = kind == 'goods' or (left is None and kind != 'food')
    fresh = False
    last = False
    if is_goods:
        m = _g(P, ['price', 'goods', grade], {'A': 0.84, 'B': 0.72}.get(grade, 0.60))
    else:
        fresh = (left is not None and left <= 168) if shelf is None else shelf <= 168
        if fresh:
            m = _g(P, ['price', 'fresh', grade], {'A': 0.80, 'B': 0.70}.get(grade, 0.58))
            if left is not None and left < _g(P, ['price', 'fresh_last_hours'], 6):
                m = _g(P, ['price', 'fresh_last_m'], 0.45)
                last = True
        else:
            d = (left or 0) / 24.0
            if d >= 14:
                m = _g(P, ['price', 'long_life', 'd14'], 0.84)
            elif d >= 5:
                m = _g(P, ['price', 'long_life', 'd5'], 0.72)
            else:
                m = _g(P, ['price', 'long_life', 'short'], 0.60)
                last = d < 1
    adj, cat = pr_adj(unit, P)
    m += adj
    st = 0.0 if last else pr_stale(unit, P, now)
    m += st
    cap = pr_skucap(unit.get('sku'), P)
    if cap is not None:
        m = min(m, cap)
    if arm:
        m -= _g(P, ['price', 'arm_gap'], 0.08)
    m = min(m, 1.0)
    price = int(round(lp * m / 10.0)) * 10
    floor = pr_floor(cost, _g(P, ['price', 'floor_margin'], 1.08), any_money=last)
    price = max(price, floor)
    if lp and price > lp:
        price = max(floor, lp)
    cheap = grade == 'C' or last or (lp > 0 and price < 0.55 * lp)
    return {'price': price, 'floor': floor, 'm': round(m, 3), 'adj': adj, 'stale': st, 'cat': cat,
            'fresh': fresh, 'left_h': None if left is None else round(left, 1), 'cheap': cheap,
            'goods': is_goods, 'grade': grade}


def pr_discount(price, floor, pct):
    p = int(price * (1 - float(pct)) / 10) * 10
    return max(p, floor)


def run(args, kit):
    if (args or {}).get('op') == 'refresh' and not kit.testing:
        import httpx
        rows = httpx.get(kit.market + '/api/catalog', timeout=40).json()
        if isinstance(rows, dict):
            rows = rows.get('items') or rows.get('catalog') or []
        m = {r['sku']: r.get('category') for r in rows if isinstance(r, dict) and r.get('sku')}
        tmp = 'state/a2a_cat.json.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'t': time.time(), 'm': m}, f, ensure_ascii=False)
        os.replace(tmp, 'state/a2a_cat.json')
        return {'ok': True, 'n': len(m)}
    now = 1000000
    P = {'stale': {'h24': -0.10, 'h48': -0.20}, 'price': {'fresh_last_hours': 12, 'adj': {'반찬/젓갈': 0.02}}}
    b = {'sku': 'R', 'category': '식품>곡물', 'list_price': 10000, 'cost': 3000, 'grade': 'A', 'kind': 'food',
         'expires_at': now + 20 * 86400, 'supplied_at': now - 3600}
    q0 = pr_quote(b, {'R': 720}, 0, P, now)
    q1 = pr_quote(dict(b, supplied_at=now - 25 * 3600), {'R': 720}, 0, P, now)
    q2 = pr_quote(dict(b, supplied_at=now - 49 * 3600), {'R': 720}, 0, P, now)
    assert abs(q0['m'] - q1['m'] - 0.10) < 1e-6, (q0, q1)
    assert abs(q0['m'] - q2['m'] - 0.20) < 1e-6, (q0, q2)
    q3 = pr_quote(dict(b, cost=7500, supplied_at=now - 49 * 3600), {'R': 720}, 0, P, now)
    assert q3['price'] >= q3['floor'] and pr_net(q3['price']) >= 7500 * 1.08
    q4 = pr_quote(dict(b, sku='V', expires_at=now + 10 * 3600), {'V': 48}, 0, P, now)
    assert q4['m'] == 0.45, q4
    k = {'sku': 'G02f9f99c', 'category': '식품>반찬/젓갈', 'list_price': 20000, 'cost': 8000, 'grade': 'A',
         'kind': 'food', 'expires_at': now + 150 * 3600, 'supplied_at': now - 3600}
    q5 = pr_quote(k, {'G02f9f99c': 168}, 0, P, now)
    assert q5['m'] <= 0.70 and q5['price'] == 14000, q5
    q6 = pr_quote(dict(k, cost=13000), {'G02f9f99c': 168}, 0, P, now)
    assert q6['price'] == q6['floor'] and q6['price'] > 14000, q6
    return {'ok': True, 'm': [q0['m'], q1['m'], q2['m'], q4['m'], q5['m']], 'kimchi': [q5['price'], q6['price']]}
