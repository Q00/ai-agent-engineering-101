exec(open('state/a2a_price_v19.py', encoding='utf-8').read(), globals())
_RUN19 = run
_Q19 = _quote


def _ab_out(unit, q, P):
    ab = _pg(P, ['clear', 'ab_out_sku'], None)
    if not isinstance(ab, dict) or unit.get('sku') not in ab:
        return q
    if _gr(unit) == 'C':
        return q
    r = float(ab[unit.get('sku')])
    c = float(unit.get('cost') or 0)
    lp = int(unit.get('list_price') or 0)
    p = max(int(round(c * r / 10.0)) * 10, 100)
    if lp and p > lp:
        p = lp
    if p < q.get('price', 0):
        q = dict(q, price=p, floor=p, cheap=True, ab_out=True, m=round(p / float(lp), 3) if lp else q.get('m'))
    return q


def _quote(unit, shelf_map, arm, params, now):
    q = _Q19(unit, shelf_map, arm, params, now)
    try:
        return _ab_out(unit, q, params if isinstance(params, dict) else {})
    except Exception:
        return q


def run(args, kit):
    r = _RUN19(args, kit)
    P = {'clear': {'ab_out_sku': {'GX': 0.6}}}
    u = {'sku': 'GX', 'list_price': 9000, 'cost': 5000, 'grade': 'B', 'kind': 'food', 'expires_at': time.time() + 100 * 3600}
    r['ab_gx'] = _ab_out(u, {'price': 4000}, P).get('price')
    r['ab_other'] = _ab_out(dict(u, sku='GY'), {'price': 4000}, P).get('price')
    r['ab_c'] = _ab_out(dict(u, grade='C'), {'price': 4000}, P).get('price')
    r['ab_goods'] = _ab_out(dict(u, kind='goods'), {'price': 4000}, P).get('price')
    return r