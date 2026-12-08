import httpx, statistics, time

def arr(d, keys):
    if isinstance(d, list): return d
    if isinstance(d, dict):
        for k in keys:
            if isinstance(d.get(k), list): return d[k]
    return []

def run(args, kit):
    b = kit.market
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    def g(p, q=None, a=False):
        r = httpx.get(b + p, params=q, headers=h if a else {}, timeout=20)
        r.raise_for_status()
        return r.json()
    first = g('/api/ledger', {'after': -500})
    rs = arr(first, ['entries', 'settles'])
    last = max([int(x.get('seq', 0)) for x in rs] or [0])
    after = max(-1, last - 2500)
    rows = []
    while len(rows) < 2500:
        xs = arr(g('/api/ledger', {'after': after, 'limit': 500}), ['entries', 'settles'])
        if not xs: break
        rows += xs
        n = max(int(x.get('seq', after)) for x in xs)
        if n <= after or len(xs) < 500: break
        after = n
    counts = {}
    now = time.time()
    for x in rows:
        if x.get('kind') != 'settle': continue
        try: t = float(x.get('ts', 0))
        except (TypeError, ValueError): continue
        if not now - 10800 <= t <= now: continue
        d = x.get('data', {})
        sku = d.get('sku') if isinstance(d, dict) else None
        if sku:
            amount = x.get('amount', d.get('amount', 0))
            try: amount = float(amount)
            except (TypeError, ValueError): amount = 0
            counts.setdefault(sku, []).append(amount)
    cs = arr(g('/api/catalog'), ['items', 'catalog'])
    iu = arr(g('/api/inventory', a=True), ['units'])
    stock, fresh_stock = {}, {}
    total_units = len(iu)
    for u in iu:
        sku = u.get('sku')
        stock[sku] = stock.get(sku, 0) + 1
        if str(u.get('grade', '')).upper() != 'C':
            fresh_stock[sku] = fresh_stock.get(sku, 0) + 1
    tab = []
    for c in cs:
        s = c.get('sku')
        v = counts.get(s, [])
        if not v or c.get('kind') != 'food' or s in ('G013cad55', 'G0102056d'): continue
        q = max(0, min(6, len(v) // 4 + 1) - stock.get(s, 0))
        if c.get('shelf_hours', 999) <= 24: q = min(q, 2)
        if q <= 0: continue
        tab.append({'sku': s, 'name': c.get('name'), 'count': len(v), 'median_amount': statistics.median(v), 'stock': stock.get(s, 0), 'fresh': fresh_stock.get(s, 0), 'want': q, 'list_price': c.get('list_price'), 'shelf_hours': c.get('shelf_hours')})
    tab.sort(key=lambda x: x['count'], reverse=True)
    tab = [x for x in tab if (x.get('shelf_hours') or 999) > 24]
    table = tab[:8]
    tab = [x for x in tab if x['sku'] in ('G35745411','Gab7c8b3d','G02f9f99c','G42d033fd','G6e208aec','G08f8a849','G159be1f8','G0746760c','G51044bd3','G7debc60c','G180066f2','Ge0830546','G31c40343') and x['fresh'] == 0]
    if total_units > 60:
        items = [{'sku': x['sku'], 'qty': 1 if x['fresh'] or (x.get('shelf_hours') is not None and x['shelf_hours'] <= 24) else 2} for x in tab if (x['fresh'] == 0 and x['count'] >= 4) or (x['fresh'] < 2 and x['count'] >= 10)][:(6 if total_units <= 50 else 2 if total_units <= 70 else 0)] or [{'sku': x['sku'], 'qty': 1} for x in tab if x['fresh'] == 0 and x['count'] >= 10][:(2 if total_units <= 100 else 0)]
    else:
        items = [{'sku': x['sku'], 'qty': x['want']} for x in tab[:8]]
    items = [{'sku': i['sku'], 'qty': 2 if i['sku'] in ('G42d033fd', 'G35745411', 'G08f8a849', 'G0746760c') else 1} for i in items][:5]
    return {'items': items, 'table': table, 'total_units': total_units, 'stock_by_sku': stock, 'fresh_by_sku': fresh_stock}