import httpx, statistics
from concurrent.futures import ThreadPoolExecutor

PATHS = {'restock': '/api/restock', 'village': '/api/village', 'ledger': '/api/ledger?after=-800', 'supply_prices': '/api/supply-prices', 'shops': '/api/shops', 'demand': '/api/demand'}

def load_json(base, path):
    try:
        r = httpx.get(base.rstrip('/') + path, timeout=10)
        if r.status_code != 200:
            return {'_error': 'HTTP %s %s' % (r.status_code, r.text[:120])}
        return r.json()
    except Exception as e:
        return {'_error': '%s: %s' % (type(e).__name__, e)}

def load_all(base):
    with ThreadPoolExecutor(6) as ex:
        futs = {k: ex.submit(load_json, base, p) for k, p in PATHS.items()}
        return {k: f.result() for k, f in futs.items()}

def _list(body, *keys):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in keys:
            v = body.get(k)
            if isinstance(v, list):
                return v
            if isinstance(v, dict):
                return [dict(x, sku=x.get('sku', s)) if isinstance(x, dict) else {'sku': s, 'value': x} for s, x in v.items()]
    return []

def _num(x):
    try:
        return float(x)
    except Exception:
        return None

def _shop_skus(shop):
    out = {}
    st = None
    for k in ('stock', 'skus', 'items', 'inventory', 'units'):
        if shop.get(k) is not None:
            st = shop.get(k); break
    if isinstance(st, dict):
        for s, q in st.items():
            n = _num(q.get('qty', q.get('stock', q.get('count', 1))) if isinstance(q, dict) else q)
            if n and n > 0:
                out[s] = q.get('name') if isinstance(q, dict) else None
    elif isinstance(st, list):
        for it in st:
            if isinstance(it, str):
                out[it] = None
            elif isinstance(it, dict):
                s = it.get('sku') or it.get('item') or it.get('id')
                n = _num(it.get('qty', it.get('stock', it.get('count', 1))))
                if s and n and n > 0:
                    out[s] = it.get('name')
    return out

def run(args, kit):
    errors = {}
    d = load_all(kit.market)
    for k, v in d.items():
        if isinstance(v, dict) and v.get('_error'):
            errors[k] = v['_error']; d[k] = {}
    me = kit.name
    rs = d.get('restock') if isinstance(d.get('restock'), dict) else {}
    restock = {k: rs.get(k) for k in ('now', 'next_open', 'closes_at', 'open')}
    vil = d.get('village') if isinstance(d.get('village'), dict) else {}
    village = {k: vil.get(k) for k in ('day', 'part', 'weather', 'market_day', 'payday', 'in_town')}

    entries = [e for e in _list(d.get('ledger'), 'entries', 'ledger', 'items') if isinstance(e, dict)]
    def dat(e):
        x = e.get('data'); return x if isinstance(x, dict) else {}
    our_units = set()
    for e in entries:
        if e.get('kind') == 'supply' and dat(e).get('shop') == me:
            us = dat(e).get('units')
            if isinstance(us, list):
                our_units.update(str(u) for u in us)
    settles = [e for e in entries if e.get('kind') == 'settle']
    broken_count = sum(1 for e in entries if e.get('kind') == 'broken')
    settles.sort(key=lambda e: (_num(e.get('ts')) or 0, _num(e.get('seq')) or 0))

    ours = [e for e in settles if str(dat(e).get('unit')) in our_units]
    rev = 0; by = {}
    for e in ours:
        a = _num(dat(e).get('amount')) or 0
        rev += a
        b = by.setdefault(dat(e).get('sku'), [0, 0])
        b[0] += 1; b[1] += a
    our_sales = {'count': len(ours), 'revenue': int(rev),
        'last': [{'ts': e.get('ts'), 'sku': dat(e).get('sku'), 'name': dat(e).get('name'), 'amount': dat(e).get('amount'), 'grade': dat(e).get('grade')} for e in reversed(ours[-10:])],
        'by_sku': {str(s): {'units': v[0], 'avg_price': round(v[1] / v[0])} for s, v in by.items()}}

    amounts = [_num(dat(e).get('amount')) for e in settles]
    amounts = [a for a in amounts if a is not None]
    top_sold = []
    if settles:
        newest = _num(settles[-1].get('ts')) or 0
        win = 7200000 if newest > 1e12 else 7200
        g = {}
        for e in settles:
            t = _num(e.get('ts'))
            if t is not None and t < newest - win:
                continue
            x = dat(e); s = x.get('sku')
            if not s:
                continue
            r = g.setdefault(s, {'sku': s, 'name': x.get('name'), 'units': 0, 'tot': 0, 'shops': set()})
            r['units'] += 1; r['tot'] += _num(x.get('amount')) or 0
            if x.get('shop'):
                r['shops'].add(str(x.get('shop')))
            if x.get('name'):
                r['name'] = x.get('name')
        for r in sorted(g.values(), key=lambda r: -r['units'])[:15]:
            top_sold.append({'sku': r['sku'], 'name': r['name'], 'units': r['units'], 'avg_price': round(r['tot'] / r['units']), 'shops': len(r['shops'])})

    shops = [s for s in _list(d.get('shops'), 'shops', 'items') if isinstance(s, dict)]
    cnt = {}; names = {}; our_skus = []
    for sh in shops:
        sk = _shop_skus(sh)
        for s, n in sk.items():
            cnt[s] = cnt.get(s, 0) + 1
            if n:
                names[s] = n
        if sh.get('name') == me:
            our_skus = sorted(sk)
    herd = sorted([{'sku': s, 'name': names.get(s), 'shops': c} for s, c in cnt.items() if c >= 3], key=lambda h: -h['shops'])

    surge = []
    for it in _list(d.get('supply_prices'), 'prices', 'items', 'skus', 'supply'):
        if not isinstance(it, dict):
            continue
        f = None
        for k in ('factor', 'multiplier', 'surge_factor'):
            if _num(it.get(k)) is not None:
                f = _num(it.get(k)); break
        flag = it.get('surge')
        if flag is True or (_num(flag) or 0) > 1 or (f is not None and f > 1):
            surge.append({'sku': it.get('sku') or it.get('id'), 'name': it.get('name'), 'factor': f if f is not None else (_num(flag) if not isinstance(flag, bool) else None)})

    dm = d.get('demand')
    demand = _list(dm, 'categories', 'demand', 'items') or (dm if isinstance(dm, dict) else [])
    herd_s = {h['sku'] for h in herd}; surge_s = {s['sku'] for s in surge}
    return {'ok': not errors.get('ledger'), 'restock': restock, 'village': village, 'shop_count': len(shops),
        'settle_count': len(settles), 'median_amount': statistics.median(amounts) if amounts else None,
        'broken_count': broken_count, 'top_sold': top_sold, 'our_sales': our_sales,
        'our_units_in_ledger': len(our_units), 'herd': herd, 'surge': surge, 'demand': demand,
        'our_skus': our_skus, 'our_skus_in_herd': [s for s in our_skus if s in herd_s],
        'our_skus_in_surge': [s for s in our_skus if s in surge_s], 'errors': errors}
