import time, json, os
exec(open('state/a2a_price_v14.py', encoding='utf-8').read(), globals())
_CP_OLD = _cprice


def _pg(P, path, d=None):
    o = P
    for k in path:
        if not isinstance(o, dict) or k not in o:
            return d
        o = o[k]
    return o


def _ricec(unit, q, P):
    cs = _pg(P, ['clear', 'c_sell_sku'], None)
    if not isinstance(cs, dict):
        return None
    sku = str(unit.get('sku') or '')
    try:
        ratio = float(cs.get(sku))
    except Exception:
        return None
    if not (0 < ratio <= 1):
        return None
    exp = float(unit.get('expires_at') or 0)
    try:
        ct = float(_pg(P, ['endgame', 'close_ts'], 0) or 0)
        if ct > 1e9:
            exp = min(exp, ct) if exp > 1e9 else ct
    except Exception:
        pass
    left = (exp - time.time()) / 3600.0 if exp > 1e9 else 0
    try:
        mh = float(cs.get('min_left_h', 120))
    except Exception:
        mh = 120.0
    if left < mh:
        return None
    lp = int(unit.get('list_price') or 0)
    c = float(unit.get('cost') or 0)
    if lp <= 0:
        return None
    fl = int(-(-((c * 1.1 + 210) / 0.99) // 10) * 10)
    p = max(int(round(lp * ratio / 10.0)) * 10, fl)
    p = min(p, lp)
    base = q if isinstance(q, dict) else {}
    return dict(base, price=p, floor=fl, clear=False, cheap=False, rice_c=True, m=round(p / float(lp), 3))


def _skuratio(unit, P):
    rs = _pg(P, ['clear', 'c_any_ratio_sku'], None)
    if isinstance(rs, dict) and unit.get('sku') in rs:
        try:
            return float(rs[unit.get('sku')])
        except Exception:
            return None
    return None


def _cprice(unit, q, params):
    try:
        if _gr(unit) != 'C':
            return q
        P = params if isinstance(params, dict) else {}
        try:
            rq = _ricec(unit, q, P)
            if rq is not None:
                return rq
        except Exception:
            pass
        sr = _skuratio(unit, P)
        if sr is not None:
            c = float(unit.get('cost') or 0)
            lp = int(unit.get('list_price') or 0)
            p = max(int(round(c * sr / 10.0)) * 10, 100)
            try:
                _ap = float(_pg(P, ['clear', 'c_out', 'abs_price'], 0) or 0)
                if _ap >= 1 and _pg(P, ['clear', 'c_out', 'on'], False):
                    p = int(_ap)
            except Exception:
                pass
            if lp and p > lp:
                p = lp
            q = dict(q, price=p, floor=p, clear=True, cheap=True)
            if lp:
                q['m'] = round(p / float(lp), 3)
            return q
        q = _CP_OLD(unit, q, params)
        c = float(unit.get('cost') or 0)
        lp = int(unit.get('list_price') or 0)
        exp = float(unit.get('expires_at') or 0)
        left = (exp - time.time()) / 3600.0 if exp > 1e9 else 0
        sh = float(_g(P, ['clear', 'c_short_h'], 24) or 24)
        lm = float(_g(P, ['clear', 'c_list_min'], 0.30) or 0.30)
        r = float(_g(P, ['clear', 'c_any_ratio'], 0.6) or 0.6)
        if lp and left >= sh:
            p = max(int(round(c * r / 10.0)) * 10, int(round(lp * lm / 10.0)) * 10, 100)
            p = min(p, lp)
            q = dict(q, price=p, floor=p, clear=True, cheap=True, m=round(p / float(lp), 3))
    except Exception:
        pass
    return q


_Q15 = _quote


def _shelf_h(sku):
    try:
        rd = json.load(open('state/reply_dict.json', encoding='utf-8'))
        for k in ('c_shelf_h', 'c_shelf_h_all'):
            v = (rd.get(k) or {}).get(sku)
            if v:
                return float(v)
    except Exception:
        pass
    return 0.0


def _quote(unit, shelf_map, arm, params, now):
    q = _Q15(unit, shelf_map, arm, params, now)
    try:
        if _gr(unit) == 'C' or str(unit.get('kind') or '') == 'goods' or not q.get('fresh') or q.get('left_h') is None:
            return q
        P = params if isinstance(params, dict) else {}
        sh = _shelf_h(unit.get('sku'))
        if sh <= 0 or q['left_h'] < float(_g(P, ['price', 'fresh_last_hours'], 6) or 6):
            return q
        if q['left_h'] / sh >= float(_g(P, ['price', 'old_ab', 'ratio'], 0.55) or 0.55):
            return q
        c = float(unit.get('cost') or 0)
        lp = int(unit.get('list_price') or 0)
        cr = float(_g(P, ['price', 'old_ab', 'cost_ratio'], 0.6) or 0.6)
        lm = float(_g(P, ['price', 'old_ab', 'list_min'], 0.3) or 0.3)
        p = max(int(round(c * cr / 10.0)) * 10, int(round(lp * lm / 10.0)) * 10, 100)
        if p < q['price']:
            q = dict(q, price=p, floor=p, old_ab=True, cheap=True, m=round(p / float(lp), 3) if lp else q.get('m'))
    except Exception:
        pass
    return q


_Q18 = _quote


def _bc_price(unit, q, P, now):
    bc = _pg(P, ['clear', 'before_c'], None)
    if not isinstance(bc, dict):
        return q
    if _gr(unit) == 'C' or str(unit.get('kind') or '') == 'goods':
        return q
    sh = _shelf_h(unit.get('sku'))
    exp = float(unit.get('expires_at') or 0)
    if sh <= 0 or exp < 1e9:
        return q
    h = (exp - now) / 3600.0 - 0.45 * sh
    if h <= 0 or h >= float(bc.get('first_h', 24) or 24):
        return q
    ratio = None
    st = bc.get('steps', [])
    ss = bc.get('sku_steps')
    if isinstance(ss, dict) and isinstance(ss.get(unit.get('sku')), list):
        st = ss[unit.get('sku')]
    for hh, r in sorted((float(a), float(b)) for a, b in st):
        if h < hh:
            ratio = r
            break
    if ratio is None:
        return q
    c = float(unit.get('cost') or 0)
    lp = int(unit.get('list_price') or 0)
    p = max(int(round(c * ratio / 10.0)) * 10, 100)
    if lp and p > lp:
        p = lp
    if p < q.get('price', 0):
        q = dict(q, price=p, floor=p, cheap=True, before_c=True, m=round(p / float(lp), 3) if lp else q.get('m'))
    return q


def _quote(unit, shelf_map, arm, params, now):
    q = _Q18(unit, shelf_map, arm, params, now)
    try:
        return _bc_price(unit, q, params if isinstance(params, dict) else {}, now)
    except Exception:
        return q


def run(args, kit):
    globals()['_TESTING'] = bool(getattr(kit, 'testing', False))
    now = time.time()
    P = {'clear': {'c_sell_sku': {'G3c4127d8': 0.75, 'min_left_h': 120}, 'c_any_ratio_sku': {'GK': 0.1}}}
    u = {'sku': 'GT', 'list_price': 4580, 'cost': 1000, 'grade': 'C', 'kind': 'food', 'expires_at': now + 72 * 3600}
    a = _cprice(u, {'price': 5000}, P).get('price')
    r = dict(u, sku='G3c4127d8', list_price=7700, cost=2927, expires_at=now + 228 * 3600)
    b = _cprice(r, {'price': 3460}, P).get('price')
    c = _cprice(dict(r, expires_at=now + 50 * 3600), {'price': 3460}, P).get('price')
    d = _cprice(dict(r, cost=6000), {'price': 3460}, P).get('price')
    k = _cprice(dict(u, sku='GK', list_price=12000, cost=4194, expires_at=now + 500 * 3600), {'price': 4460}, P).get('price')
    P2 = {'clear': {'before_c': {'first_h': 24, 'steps': [[12, 1.0], [6, 0.8], [3, 0.5]]}}}
    globals()['_shelf_h'] = lambda s: 48.0
    ub = {'sku': 'GB', 'list_price': 5000, 'cost': 2000, 'grade': 'A', 'kind': 'food', 'expires_at': now + 30 * 3600}
    bq = _bc_price(ub, {'price': 4000}, P2, now).get('price')
    bq2 = _bc_price(dict(ub, expires_at=now + 23 * 3600), {'price': 4000}, P2, now).get('price')
    return {'other_c': a, 'rice_c': b, 'rice_short': c, 'rice_dear': d, 'sku_ratio': k, 'bc_h2': bq, 'bc_h1': bq2}