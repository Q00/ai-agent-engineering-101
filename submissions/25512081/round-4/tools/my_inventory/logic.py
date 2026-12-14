import httpx

def run(args, kit):
    with httpx.Client(timeout=30) as c:
        r = c.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')})
    if r.status_code != 200:
        return {'status': r.status_code, 'text': r.text[:300]}
    b = r.json()
    if args.get('full'):
        return {'status': 200, 'body': b}
    units = []
    for u in b.get('units') or []:
        units.append([u.get('unit'), u.get('sku'), (u.get('name') or '')[:40], u.get('grade'), u.get('cost'), u.get('list_price'), int(u.get('expires_at') or 0)])
    return {'status': 200, 'balance': b.get('balance'), 'restock': b.get('restock'), 'count': len(units), 'units': units}
