import httpx

def run(args, kit):
    base = kit.market.rstrip('/')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(base + '/api/inventory', headers=headers, timeout=30)
    if r.status_code != 200:
        return {'error': 'status %d' % r.status_code, 'body': r.text[:300]}
    j = r.json()
    units = [{'unit': u.get('unit'), 'sku': u.get('sku'), 'name': u.get('name'), 'cost': u.get('cost'), 'grade': u.get('grade'), 'expires_at': u.get('expires_at')} for u in j.get('units', [])]
    return {'balance': j.get('balance'), 'units': units, 'restock': j.get('restock'), 'surge': j.get('surge')}
