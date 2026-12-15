import time, json, os
exec(open('state/a2a_price_v14.py', encoding='utf-8').read(), globals())
_CP_OLD = _cprice


def _cprice(unit, q, params):
    try:
        if _gr(unit) != 'C':
            return q
        q = _CP_OLD(unit, q, params)
        P = params if isinstance(params, dict) else {}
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
        d = json.load(open('state/reply_dict.json', encoding='utf-8')).get('c_shelf_h') or {}
        return float(d.get(sku) or 0)
    except Exception:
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


def run(args, kit):
    globals()['_TESTING'] = bool(getattr(kit, 'testing', False))
    now = time.time()
    u = {'sku': 'GT', 'list_price': 4580, 'cost': 1000, 'grade': 'C', 'kind': 'food', 'expires_at': now + 72 * 3600}
    a = _cprice(u, {'price': 5000}, {}).get('price')
    u2 = dict(u, expires_at=now + 10 * 3600)
    b = _cprice(u2, {'price': 5000}, {}).get('price')
    return {'long': a, 'short': b}