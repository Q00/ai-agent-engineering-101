import httpx, threading, statistics
from email.utils import parsedate_to_datetime

PATHS = {'restock': '/api/restock', 'village': '/api/village', 'ledger': '/api/ledger?after=-800', 'supply': '/api/supply-prices', 'shops': '/api/shops', 'demand': '/api/demand'}

def _num(x):
    try:
        return None if x is None or isinstance(x, bool) else float(x)
    except Exception:
        return None

def fetch_all(base):
    out = {}
    def one(k, p):
        try:
            r = httpx.get(base + p, timeout=8)
            date = None
            try:
                date = int(parsedate_to_datetime(r.headers.get('date')).timestamp())
            except Exception:
                pass
            if r.status_code != 200:
                out[k] = {'ok': False, 'error': 'HTTP %s' % r.status_code, 'date': date}
                return
            out[k] = {'ok': True, 'body': r.json(), 'date': date}
        except Exception as e:
            out[k] = {'ok': False, 'error': str(e)[:120], 'date': None}
    ts = [threading.Thread(target=one, args=(k, p)) for k, p in PATHS.items()]
    for t in ts: t.start()
    for t in ts: t.join(12)
    for k in PATHS:
        out.setdefault(k, {'ok': False, 'error': 'timeout', 'date': None})
    return out

def restock_block(body, date_now):
    b = body if isinstance(body, dict) else {}
    now = _num(b.get('now'))
    if now is None:
        now = _num(date_now)
    closes = _num(b.get('closes_at'))
    opens = _num(b.get('opens_at'))
    if opens is None:
        opens = _num(b.get('next_open'))
    source = 'api'
    if opens is None and closes is not None:
        if now is not None and closes > now:
            opens, source = closes - 180, 'derived'
        else:
            opens, source = closes + 1200 - 180, 'derived_next'
    if opens is None:
        source = 'none'
    i = lambda v: None if v is None else int(v)
    s2o = None if opens is None or now is None else int(max(0, opens - now))
    s2c = None if closes is None or now is None else int(closes - now)
    is_open = bool(opens is not None and closes is not None and now is not None and opens <= now < closes)
    return {'now': i(now), 'open': is_open, 'opens_at': i(opens), 'closes_at': i(closes), 'seconds_to_open': s2o, 'seconds_to_close': s2c, 'source': source, 'api_open': b.get('open')}

def f(e, k):
    d = e.get('data') if isinstance(e.get('data'), dict) else {}
    v = d.get(k)
    return v if v is not None else e.get(k)

def entries_of(body):
    if isinstance(body, list):
        return [e for e in body if isinstance(e, dict)]
    if isinstance(body, dict):
        for k in ('entries', 'ledger', 'items', 'rows'):
            if isinstance(body.get(k), list):
                return [e for e in body[k] if isinstance(e, dict)]
    return []

def list_of(body, keys):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in keys:
            if isinstance(body.get(k), (list, dict)):
                return body[k]
    return []

def shop_skus(shop):
    st = shop.get('stock') or shop.get('inventory') or shop.get('items') or []
    res = {}
    if isinstance(st, dict):
        for sku, q in st.items():
            q = q.get('qty') if isinstance(q, dict) else q
            if (_num(q) or 0) > 0: res[sku] = None
    elif isinstance(st, list):
        for it in st:
            if not isinstance(it, dict): continue
            sku = it.get('sku') or it.get('item')
            q = _num(it.get('qty', it.get('count', 1)))
            if sku and (q or 0) > 0: res[sku] = it.get('name')
    return res

def run(args, kit):
    try:
        return _run(kit)
    except Exception as e:
        return {'ok': False, 'error': 'internal: %s' % str(e)[:200]}

def _run(kit):
    r = fetch_all(kit.market.rstrip('/'))
    errors = {k: v['error'] for k, v in r.items() if not v['ok']}
    date_now = next((v['date'] for k, v in r.items() if v.get('date')), None)
    rs = restock_block(r['restock'].get('body'), r['restock'].get('date') or date_now)
    now = rs['now']
    ents = entries_of(r['ledger'].get('body'))
    settles = [e for e in ents if e.get('kind') == 'settle']
    broken = [e for e in ents if 'broken' in str(e.get('kind') or '')]
    amounts = [_num(f(e, 'amount')) for e in settles]
    amounts = [a for a in amounts if a is not None]
    tss = [_num(e.get('ts')) for e in ents if _num(e.get('ts')) is not None]
    ref = now if now is not None else (max(tss) if tss else None)
    cutoff = None if ref is None else ref - 7200
    agg = {}
    for e in settles:
        t = _num(e.get('ts'))
        if cutoff is not None and t is not None and t < cutoff: continue
        sku = f(e, 'sku')
        if not sku: continue
        a = agg.setdefault(sku, {'sku': sku, 'name': f(e, 'name'), 'units': 0, 'sum': 0, 'shops': set()})
        a['units'] += 1
        a['sum'] += _num(f(e, 'amount')) or 0
        if f(e, 'shop'): a['shops'].add(str(f(e, 'shop')))
    top = sorted(agg.values(), key=lambda a: -a['units'])[:15]
    top_sold = [{'sku': a['sku'], 'name': (a['name'] or '')[:20], 'units': a['units'], 'avg_price': int(a['sum'] / a['units']), 'shops': len(a['shops'])} for a in top]
    our_units, our_skus = set(), set()
    for e in ents:
        if e.get('kind') == 'supply' and f(e, 'shop') == kit.name:
            u = f(e, 'unit'); us = f(e, 'units')
            for x in ([u] if u else []) + (us if isinstance(us, list) else []):
                our_units.add(str(x))
            if f(e, 'sku'): our_skus.add(f(e, 'sku'))
    ours = [e for e in settles if f(e, 'unit') is not None and str(f(e, 'unit')) in our_units]
    by_sku = {}
    for e in ours:
        b = by_sku.setdefault(f(e, 'sku'), {'units': 0, 'sum': 0})
        b['units'] += 1; b['sum'] += _num(f(e, 'amount')) or 0
    ours_sorted = sorted(ours, key=lambda e: -(_num(e.get('ts')) or 0))
    our_sales = {'count': len(ours), 'revenue': int(sum(_num(f(e, 'amount')) or 0 for e in ours)),
                 'by_sku': {k: {'units': v['units'], 'avg_price': int(v['sum'] / v['units'])} for k, v in by_sku.items()},
                 'last': [{'ts': e.get('ts'), 'sku': f(e, 'sku'), 'name': (f(e, 'name') or '')[:20], 'amount': f(e, 'amount'), 'grade': f(e, 'grade')} for e in ours_sorted[:10]]}
    shops = list_of(r['shops'].get('body'), ('shops', 'items'))
    shops = [s for s in (shops if isinstance(shops, list) else []) if isinstance(s, dict)]
    cnt, names = {}, {}
    for s in shops:
        sk = shop_skus(s)
        if s.get('name') == kit.name: our_skus |= set(sk)
        for k, n in sk.items():
            cnt[k] = cnt.get(k, 0) + 1
            if n: names[k] = n
    herd = sorted([{'sku': k, 'name': (names.get(k) or (agg.get(k) or {}).get('name') or '')[:20], 'shops': c} for k, c in cnt.items() if c >= 3], key=lambda h: -h['shops'])
    sp = list_of(r['supply'].get('body'), ('prices', 'items', 'skus'))
    if isinstance(sp, dict):
        sp = [dict(v, sku=k) if isinstance(v, dict) else {'sku': k, 'price': v} for k, v in sp.items()]
    surge = []
    for p in sp if isinstance(sp, list) else []:
        if not isinstance(p, dict): continue
        price, base = _num(p.get('price')), _num(p.get('base') or p.get('base_price'))
        mult = _num(p.get('surge') or p.get('multiplier'))
        if p.get('surge') is True or (mult and mult > 1) or (price and base and price > base * 1.2):
            surge.append({'sku': p.get('sku'), 'name': (p.get('name') or '')[:20], 'price': p.get('price'), 'surge': p.get('surge', mult)})
    surge_skus = {s['sku'] for s in surge}
    herd_skus = {h['sku'] for h in herd}
    return {'ok': r['restock']['ok'] and r['ledger']['ok'], 'errors': errors, 'restock': rs,
            'village': r['village'].get('body'), 'shop_count': len(shops), 'settle_count': len(settles),
            'median_amount': int(statistics.median(amounts)) if amounts else None, 'broken_count': len(broken),
            'top_sold': top_sold, 'our_sales': our_sales, 'our_units_in_ledger': len(our_units),
            'herd': herd[:15], 'surge': surge[:15], 'our_skus_in_herd': sorted(our_skus & herd_skus),
            'our_skus_in_surge': sorted(our_skus & surge_skus), 'demand': str(r['demand'].get('body'))[:300]}
