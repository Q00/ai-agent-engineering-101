import time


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
    p = 10
    lo, hi = 0, 10 ** 8
    while lo < hi:
        mid = (lo + hi) // 2
        if pr_net(mid) >= need:
            hi = mid
        else:
            lo = mid + 1
    p = ((lo + 9) // 10) * 10
    return p


def pr_left_hours(unit, now=None):
    now = now or time.time()
    try:
        return (float(unit.get('expires_at')) - now) / 3600.0
    except Exception:
        return None


def pr_quote(unit, shelf_map, arm, params, now=None):
    now = now or time.time()
    P = params or {}
    lp = int(unit.get('list_price') or 0)
    cost = float(unit.get('cost') or 0)
    grade = str(unit.get('grade') or 'B')[:1].upper()
    kind = str(unit.get('kind') or '')
    left = pr_left_hours(unit, now) if unit.get('expires_at') else None
    shelf = None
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
        if shelf is None:
            fresh = left is not None and left <= 168
        else:
            fresh = shelf <= 168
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
    if arm:
        m -= _g(P, ['price', 'arm_gap'], 0.08)
    m = min(m, 1.0)
    price = int(round(lp * m / 10.0)) * 10
    floor = pr_floor(cost, _g(P, ['price', 'floor_margin'], 1.08), any_money=last)
    price = max(price, floor)
    if lp and price > lp:
        price = max(floor, lp)
    cheap = grade == 'C' or last or (lp > 0 and price < 0.55 * lp)
    return {'price': price, 'floor': floor, 'm': round(m, 3), 'fresh': fresh,
            'left_h': None if left is None else round(left, 1), 'cheap': cheap,
            'goods': is_goods, 'grade': grade}


def pr_discount(price, floor, pct):
    p = int(price * (1 - float(pct)) / 10) * 10
    return max(p, floor)


def run(args, kit):
    now = 1000000
    rice = {'sku': 'R', 'list_price': 20000, 'cost': 7000, 'grade': 'C', 'kind': 'food', 'expires_at': now + 6 * 86400}
    q = pr_quote(rice, {'R': 720}, 0, {}, now)
    veg = {'sku': 'V', 'list_price': 5000, 'cost': 2000, 'grade': 'A', 'kind': 'food', 'expires_at': now + 40 * 3600}
    v = pr_quote(veg, {'V': 48}, 0, {}, now)
    v1 = pr_quote(veg, {'V': 48}, 1, {}, now)
    ok = (not q['fresh'] and q['price'] == 14400 and v['fresh'] and v['price'] == 4000
          and v1['price'] == 3600 and pr_net(q['floor']) >= 7560 and pr_discount(4000, 3500, 0.05) == 3800)
    return {'ok': ok, 'rice': q, 'veg': v}
