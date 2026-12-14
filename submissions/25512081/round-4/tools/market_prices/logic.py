import json, math, time
import httpx

CACHE = 'market_cache.json'

def _ts(e):
    d = e.get('data') or {}
    for v in (e.get('ts'), e.get('time'), e.get('at'), d.get('ts'), d.get('time')):
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
            return v / 1000.0 if v > 1e12 else float(v)
    return 0.0

def _num(*vals):
    for v in vals:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v)
    return None

def _med(xs):
    xs = sorted(xs)
    n = len(xs)
    if not n:
        return None
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2

def _compact(e):
    k = e.get('kind')
    if k not in ('settle', 'supply'):
        return None
    d = e.get('data') or {}
    sku = d.get('sku') or d.get('item')
    if not sku:
        return None
    r = {'seq': e.get('seq'), 'kind': k, 'ts': _ts(e), 'sku': sku, 'name': str(d.get('name') or d.get('title') or '')[:40]}
    if k == 'settle':
        r['price'] = _num(d.get('price'), d.get('amount'), d.get('paid'))
    else:
        r['total'] = _num(d.get('total'), d.get('amount'))
        r['qty'] = _num(d.get('qty'), d.get('quantity'), d.get('count'))
    return r

def run(args, kit):
    skus = args.get('skus') or []
    hours = float(args.get('hours') or 24)
    try:
        with open(CACHE) as f:
            cache = json.load(f)
    except Exception:
        cache = {}
    last = int(cache.get('last_seq') or 0)
    items = cache.get('entries') if isinstance(cache.get('entries'), list) else []
    err = None
    with httpx.Client(timeout=30) as c:
        for _ in range(400):
            r = c.get(kit.market + '/api/ledger', params={'after': last})
            if r.status_code != 200:
                err = {'error': r.status_code}
                break
            page = r.json()
            if isinstance(page, dict):
                page = page.get('entries') or page.get('items') or []
            if not page:
                break
            for e in page:
                x = _compact(e)
                if x:
                    items.append(x)
            nl = page[-1].get('seq', last)
            if nl <= last:
                break
            last = nl
    now = time.time()
    items = [x for x in items if not x['ts'] or x['ts'] >= now - 48 * 3600]
    if not kit.testing:
        try:
            with open(CACHE, 'w') as f:
                json.dump({'last_seq': last, 'entries': items}, f, ensure_ascii=False)
        except Exception:
            pass
    cut = now - hours * 3600
    win = [x for x in items if not x['ts'] or x['ts'] >= cut]
    sales, sup, names = {}, {}, {}
    for x in win:
        names.setdefault(x['sku'], x.get('name') or '')
        if x['kind'] == 'settle' and x.get('price'):
            sales.setdefault(x['sku'], []).append(x['price'])
        elif x['kind'] == 'supply' and x.get('total') and x.get('qty'):
            sup.setdefault(x['sku'], []).append(x['total'] / x['qty'])
    if not skus:
        skus = sorted(sales, key=lambda s: -len(sales[s]))[:20]
    out = []
    for s in skus:
        sm = _med(sales.get(s, []))
        um = _med(sup.get(s, []))
        out.append({'sku': s, 'name': names.get(s, ''), 'sales': len(sales.get(s, [])), 'sale_median': sm, 'supply_median': um, 'floor': math.ceil((um + 210) / 0.99) if um is not None else None})
    res = {'last_seq': last, 'hours': hours, 'items': out}
    if err:
        res['partial_error'] = err
    return res
