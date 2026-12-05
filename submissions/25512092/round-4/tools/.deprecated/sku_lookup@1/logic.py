import httpx

def run(args, kit):
    skus = [str(s) for s in (args.get('skus') or [])]
    if kit.testing and args.get('_inventory') is not None:
        data = args['_inventory']
    else:
        r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
        data = r.json()
    units = data.get('units', []) if isinstance(data, dict) else []
    out = []
    for u in units:
        if not isinstance(u, dict):
            continue
        if str(u.get('sku', '')) in skus:
            out.append({'unit': u.get('unit'), 'sku': u.get('sku'), 'name': u.get('name'), 'category': u.get('category'), 'list_price': u.get('list_price'), 'grade': u.get('grade'), 'expires_at': u.get('expires_at')})
    return {'ok': True, 'units': out, 'count': len(out)}
