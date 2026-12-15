import httpx

def run(args, kit):
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=40)
    try:
        d = r.json()
    except Exception:
        return {'status': r.status_code, 'text': r.text[:500]}
    units = d.get('units') or []
    by = {}
    for u in units:
        k = u.get('sku')
        e = by.setdefault(k, {'sku': k, 'name': (u.get('name') or '')[:30], 'kind': u.get('kind'), 'n': 0, 'grades': {}, 'cost_sum': 0, 'min_expiry': None, 'list_price': u.get('list_price')})
        e['n'] += 1
        g = u.get('grade') or '-'
        e['grades'][g] = e['grades'].get(g, 0) + 1
        e['cost_sum'] += u.get('cost') or 0
        x = u.get('expires_at')
        if x is not None and (e['min_expiry'] is None or x < e['min_expiry']):
            e['min_expiry'] = x
    rows = sorted(by.values(), key=lambda e: -e['cost_sum'])
    return {'status': r.status_code, 'balance': d.get('balance'), 'restock': d.get('restock'), 'storage_due': d.get('storage_due_with_next_lot'), 'total_units': len(units), 'total_cost': sum(e['cost_sum'] for e in rows), 'skus': len(rows), 'rows': rows[:60]}
