import httpx

def run(args, kit):
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=30)
    d = r.json()
    units = d.get('units', [])
    groups = {}
    for u in units:
        sku = u.get('sku')
        g = groups.setdefault(sku, {'sku': sku, 'name': u.get('name'), 'count': 0, 'grades': {}})
        g['count'] += 1
        gr = u.get('grade')
        g['grades'][gr] = g['grades'].get(gr, 0) + 1
    return {'balance': d.get('balance'), 'total_units': len(units), 'skus': list(groups.values())}
