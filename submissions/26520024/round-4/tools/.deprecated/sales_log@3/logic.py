import httpx


def _num(v):
    try:
        if v is None or isinstance(v, bool):
            return None
        return int(round(float(v)))
    except Exception:
        return None


def net_of(price):
    return price - (price * 1) // 100 - 210


def load_ledger(kit):
    url = kit.market.rstrip('/') + '/api/ledger?after=-2000'
    try:
        r = httpx.get(url, timeout=20)
    except Exception as e:
        return {'ok': False, 'error': 'request failed: %s' % e}
    if r.status_code != 200:
        return {'ok': False, 'status': r.status_code, 'error': (r.text or '')[:300]}
    try:
        body = r.json()
    except Exception:
        return {'ok': False, 'error': 'ledger is not JSON'}
    return {'ok': True, 'body': body}


def _entries(body):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ('entries', 'ledger', 'items', 'rows', 'data'):
            v = body.get(k)
            if isinstance(v, list):
                return v
    return []


def summarize(entries, shop_name):
    ours = set()
    for e in entries:
        if not isinstance(e, dict) or e.get('kind') != 'supply':
            continue
        d = e.get('data') if isinstance(e.get('data'), dict) else {}
        shop = d.get('shop', e.get('shop'))
        if shop != shop_name:
            continue
        units = d.get('units')
        if isinstance(units, list):
            for u in units:
                if isinstance(u, dict):
                    u = u.get('unit') or u.get('id')
                if isinstance(u, str) and u:
                    ours.add(u)
        if isinstance(d.get('unit'), str):
            ours.add(d['unit'])
    sales = []
    skipped = 0
    seen = set()
    for e in entries:
        if not isinstance(e, dict) or e.get('kind') != 'settle':
            continue
        d = e.get('data') if isinstance(e.get('data'), dict) else {}
        unit = d.get('unit', e.get('unit'))
        if unit not in ours:
            continue
        key = (e.get('seq'), unit)
        if key in seen:
            continue
        seen.add(key)
        price = None
        for k in ('amount', 'price'):
            price = _num(d.get(k))
            if price is not None:
                break
        if price is None:
            skipped += 1
            continue
        sku = d.get('item') or d.get('sku') or e.get('item') or e.get('sku')
        sales.append({'seq': e.get('seq'), 'sku': sku, 'price': price, 'net': net_of(price), 'unit': unit})
    by_sku = {}
    for s in sales:
        b = by_sku.setdefault(str(s['sku']), {'n': 0, 'net': 0})
        b['n'] += 1
        b['net'] += s['net']
    sales_sorted = sorted(sales, key=lambda s: (s['seq'] if isinstance(s['seq'], (int, float)) else -1), reverse=True)
    return {
        'ok': True,
        'our_units_count': len(ours),
        'sales_count': len(sales),
        'revenue_gross': sum(s['price'] for s in sales),
        'revenue_net': sum(s['net'] for s in sales),
        'skipped_no_price': skipped,
        'by_sku': by_sku,
        'sales': sales_sorted[:25],
    }


def run(args, kit):
    try:
        got = load_ledger(kit)
        if not got.get('ok'):
            return got
        entries = _entries(got['body'])
        if not entries:
            return {'ok': True, 'our_units_count': 0, 'sales_count': 0, 'revenue_gross': 0, 'revenue_net': 0, 'by_sku': {}, 'sales': [], 'note': 'ledger empty'}
        return summarize(entries, kit.name)
    except Exception as e:
        return {'ok': False, 'error': 'unexpected: %s' % e}
