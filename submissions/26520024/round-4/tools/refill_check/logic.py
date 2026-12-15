import httpx, statistics

PAGE = 500
MAX_PAGES = 12


def _get(url):
    try:
        r = httpx.get(url, timeout=8)
    except Exception as e:
        return None, 'network: %s' % e
    if r.status_code != 200:
        return None, 'HTTP %s %s' % (r.status_code, r.text[:120])
    try:
        return r.json(), None
    except Exception:
        return None, 'not json'


def _rows(body):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ('entries', 'rows', 'ledger', 'items', 'data'):
            if isinstance(body.get(k), list):
                return body[k]
    return []


def load_ledger(market):
    seen = {}
    pages = 0
    err = None
    for i in range(1, MAX_PAGES + 1):
        body, e = _get('%s/api/ledger?after=-%d' % (market, PAGE * i))
        pages += 1
        if e:
            err = e
            break
        rows = [r for r in _rows(body) if isinstance(r, dict)]
        before = len(seen)
        for r in rows:
            seen[r.get('seq', id(r))] = r
        tss = [_num(r.get('ts')) for r in seen.values()]
        tss = [t for t in tss if t is not None]
        if not rows or len(seen) == before:
            break
        if tss and min(tss) <= max(tss) - 86400:
            break
    return list(seen.values()), pages, err


def load_supply_prices(market):
    return _get(market + '/api/supply-prices')


def load_catalog(market):
    return _get(market + '/api/catalog')


def _num(x):
    try:
        if x is None or isinstance(x, bool):
            return None
        return float(x)
    except Exception:
        return None


def _med(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None
    m = statistics.median(xs)
    return int(m) if m == int(m) else round(m, 1)


def _d(r):
    d = r.get('data')
    return d if isinstance(d, dict) else {}


def _sku(r):
    d = _d(r)
    return d.get('sku') or d.get('item') or r.get('sku') or r.get('item')


def _amount(r):
    d = _d(r)
    for v in (d.get('amount'), r.get('amount'), d.get('price')):
        n = _num(v)
        if n is not None:
            return n
    return None


def _unit_ids(r):
    out = []
    for u in _d(r).get('units') or []:
        if isinstance(u, dict):
            uid = u.get('id') or u.get('unit')
            if uid:
                out.append((str(uid), u.get('grade')))
        elif u is not None:
            out.append((str(u), None))
    return out


def _sku_map(body, keys):
    out = {}
    items = body if isinstance(body, list) else None
    if isinstance(body, dict):
        for k in ('items', 'skus', 'catalog', 'prices', 'supply_prices'):
            if isinstance(body.get(k), list):
                items = body[k]
                break
            if isinstance(body.get(k), dict):
                body = body[k]
                break
        if items is None:
            for s, v in body.items():
                if isinstance(v, dict):
                    out[s] = dict(v, sku=s)
                elif _num(v) is not None:
                    out[s] = {'sku': s, keys[0]: v}
            return out
    for it in items or []:
        if isinstance(it, dict):
            s = it.get('sku') or it.get('id')
            if s:
                out[str(s)] = it
    return out


def _first(d, keys):
    for k in keys:
        n = _num(d.get(k))
        if n is not None:
            return int(n)
    return None


def _left(price, cost):
    if price is None or cost is None:
        return None
    p = int(price)
    return round(p - p // 100 - 210 - cost, 1)


def run(args, kit):
    skus = (args or {}).get('skus')
    if isinstance(skus, str):
        skus = [skus]
    if not isinstance(skus, list) or not skus:
        return {'ok': False, 'error': 'skus: give 1 to 6 SKU ids'}
    skus = [str(s) for s in skus][:6]
    market = kit.market.rstrip('/')
    try:
        wallet = (kit.address('shop') or '').lower()
    except Exception:
        wallet = ''
    name = kit.name

    rows, pages, err = load_ledger(market)
    rows = [r for r in rows if _num(r.get('ts')) is not None]
    if not rows:
        return {'ok': False, 'error': err or 'empty ledger', 'rows_read': 0, 'pages': pages}
    rows.sort(key=lambda r: (_num(r.get('ts')), _num(r.get('seq')) or 0))
    now = _num(rows[-1].get('ts'))
    oldest = _num(rows[0].get('ts'))
    errors = [err] if err else []

    sp, e1 = load_supply_prices(market)
    cat, e2 = load_catalog(market)
    if e1:
        errors.append('supply-prices: ' + e1)
    if e2:
        errors.append('catalog: ' + e2)
    spm = _sku_map(sp, ['price']) if sp is not None else {}
    catm = _sku_map(cat, ['list_price']) if cat is not None else {}

    our_units = {}
    unit_grade = {}
    our_supplies = {}
    gone = set()
    for r in rows:
        k = r.get('kind')
        d = _d(r)
        if k == 'supply':
            ids = _unit_ids(r)
            for uid, g in ids:
                if g:
                    unit_grade[uid] = g
            who = str(d.get('shop') or '')
            wl = str(d.get('wallet') or d.get('shop_wallet') or d.get('buyer') or '').lower()
            if who == name or (wallet and wl == wallet):
                s = _sku(r)
                for uid, g in ids:
                    our_units[uid] = s
                qty = _num(d.get('qty')) or (len(ids) or None)
                tot = _num(d.get('total'))
                if tot is None:
                    tot = _amount(r)
                if qty and tot is not None:
                    our_supplies.setdefault(s, []).append((tot / qty, int(qty)))
        elif k in ('settle', 'expire', 'broken'):
            if d.get('unit'):
                gone.add(str(d.get('unit')))

    out = {}
    for s in skus:
        c = catm.get(s, {})
        p = spm.get(s, {})
        m4, p4, m24, o24 = [], [], [], []
        grades = {}
        last_ts = None
        supply_units = 0
        for r in rows:
            if _sku(r) != s:
                continue
            t = _num(r.get('ts'))
            k = r.get('kind')
            if k == 'supply' and t > now - 14400:
                supply_units += int(_num(_d(r).get('qty')) or len(_unit_ids(r)))
            if k != 'settle':
                continue
            a = _amount(r)
            u = str(_d(r).get('unit') or '')
            if t > now - 86400:
                m24.append(a)
                if u in our_units:
                    o24.append(a)
                    last_ts = t
            if t > now - 14400:
                m4.append(a)
                g = _d(r).get('grade') or unit_grade.get(u) or '?'
                grades.setdefault(g, []).append(a)
            elif t > now - 28800:
                p4.append(a)
        costs = []
        for cu, q in reversed(our_supplies.get(s, [])):
            costs.extend([round(cu, 1)] * q)
        costs = costs[:6]
        cmed = _med(costs)
        spn = _first(p, ('price', 'supply_price', 'unit_price', 'cost'))
        cost = cmed if cmed is not None else spn
        o_med = _med(o24)
        m_med = _med(m4)
        held = [u for u, sk in our_units.items() if sk == s]
        out[s] = {
            'name': c.get('name') or p.get('name'),
            'list_price': _first(c, ('list_price', 'price')),
            'market_4h': {'supply_units': supply_units, 'sales': len(m4), 'median_paid': m_med,
                          'median_paid_prev_4h': _med(p4),
                          'by_grade': {g: {'sales': len(v), 'median_paid': _med(v)} for g, v in grades.items()}},
            'market_24h': {'sales': len(m24), 'median_paid': _med(m24)},
            'ours_24h': {'sales': len(o24), 'median_paid': o_med, 'last_sale_ts': last_ts,
                         'amounts': [int(x) for x in o24[-5:] if x is not None]},
            'our_costs': costs,
            'our_cost_median': cmed,
            'supply_price_now': spn,
            'on_shelf': len([u for u in held if u not in gone]) if held else None,
            'left_per_unit': {
                'cost_used': cost,
                'at_our_median': _left(o_med, cost) if len(o24) >= 3 else None,
                'at_market_4h_median': _left(m_med, cost)}}
    return {'ok': True, 'now': int(now), 'rows_read': len(rows), 'pages': pages,
            'hours_covered': round((now - oldest) / 3600, 1), 'errors': errors, 'skus': out}
