import time, json, os, re

_CATMAP = {'t': 0, 'm': {}}
SKU_CAP = {'G02f9f99c': 0.70}
_MATCH = globals().get('_MATCH') if isinstance(globals().get('_MATCH'), dict) else {}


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
    try:
        return (float(unit.get('expires_at')) - (now or time.time())) / 3600.0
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
        return float(caps[sku]) if sku in caps else None
    except Exception:
        return None


def pr_match(unit, grade, P):
    try:
        e = ((P.get('price') or {}).get('match') or {}).get(unit.get('sku'))
        if not isinstance(e, dict):
            return None
        if e.get(grade) is not None:
            return float(e[grade])
        if e.get('*') is not None:
            return float(e['*'])
    except Exception:
        pass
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
                    m = d.get('m', d)
                    _CATMAP['m'] = m if isinstance(m, dict) else {}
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


def pr_rate(sku):
    try:
        with open('state/clear_rate.json', encoding='utf-8') as f:
            e = json.load(f).get(sku) or {}
        return float(e.get('sold6') or 0), max(1.0, float(e.get('held') or 1))
    except Exception:
        return 0.0, 1.0


def pr_clear(unit, shelf, left, cost, P):
    try:
        hrs = _g(P, ['clear', 'hours'], 12)
        if left is None or left > hrs or left <= 0:
            return None
        if shelf is not None and shelf > 168:
            return None
        if shelf is None and unit.get('kind') == 'goods':
            return None
        s6, held = pr_rate(unit.get('sku'))
        if s6 / 6.0 * left >= held:
            return None
        return pr_floor(cost * _g(P, ['clear', 'cost_ratio'], 0.85), 1.0)
    except Exception:
        return None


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
    fresh = last = False
    if is_goods:
        m = _g(P, ['price', 'goods', grade], {'A': 0.84, 'B': 0.72}.get(grade, 0.50))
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
            if grade == 'C':
                m = min(m, _g(P, ['price', 'long_life', 'C'], 0.50))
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
    try:
        _fs = P['price']['floor_margin_sku']
    except Exception:
        _fs = {}
    _ov = _fs.get(unit.get('sku')) if isinstance(_fs, dict) else None
    _ov = _ov if isinstance(_ov, (int, float)) and not isinstance(_ov, bool) and _ov > 0 else None
    floor = pr_floor(cost, _ov if _ov else _g(P, ['price', 'floor_margin'], 1.08), any_money=last)
    price = max(price, floor)
    if lp and price > lp:
        price = max(floor, lp)
    mt = None
    tg = pr_match(unit, grade, P)
    if tg is not None and lp:
        m2 = min(m, tg - _g(P, ['price', 'match_gap'], 0.01))
        p2 = int(round(lp * m2 / 10.0)) * 10
        mf = pr_floor(cost, _ov if _ov else _g(P, ['price', 'match_min_margin'], 1.10))
        p2 = max(p2, mf, floor)
        cp = int(lp * tg / 10) * 10
        if p2 > cp:
            p2 = max(cp, floor)
        if p2 < price:
            price, m, mt = p2, round(p2 / float(lp), 3), tg
        elif price <= lp * tg:
            mt = tg
    cf = pr_clear(unit, shelf, left, cost, P)
    if cf is not None and cf < price:
        price, floor = cf, cf
        m = round(cf / float(lp), 3) if lp else m
    try:
        if mt is None:
            _MATCH.pop(unit.get('unit'), None)
        else:
            _MATCH[unit.get('unit')] = (mt, price)
    except Exception:
        pass
    cheap = grade == 'C' or last or cf is not None or (lp > 0 and price < 0.55 * lp)
    return {'price': price, 'floor': floor, 'm': round(m, 3), 'adj': adj, 'stale': st, 'cat': cat,
            'fresh': fresh, 'left_h': None if left is None else round(left, 1), 'cheap': cheap,
            'goods': is_goods, 'grade': grade, 'match': mt, 'clear': cf is not None}


def pr_wrap(g):
    orig = g.get('st_append')
    if not callable(orig) or g.get('_ST_WRAPPED'):
        return False
    mm = g.get('_MATCH') if isinstance(g.get('_MATCH'), dict) else _MATCH

    def st_append(*a, **k):
        try:
            row = a[2] if len(a) > 2 else None
            if isinstance(row, dict) and row.get('unit') in mm and 'who' in row:
                tg, p = mm[row['unit']]
                if int(row.get('price') or 0) <= p:
                    row['match'] = tg
        except Exception:
            pass
        return orig(*a, **k)
    g['st_append'] = st_append
    g['_ST_WRAPPED'] = True
    return True


try:
    pr_wrap(globals())
except Exception:
    pass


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
    return {'ok': True}