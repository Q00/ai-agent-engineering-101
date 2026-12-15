import httpx

def run(args, kit):
    sku = str(args.get('sku',''))
    r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=10)
    r.raise_for_status()
    data = r.json()
    found = [u for u in data.get('units', []) if u.get('sku') == sku]
    return {'ok': True, 'count': len(found), 'items': [{'unit': u.get('unit'), 'sku': u.get('sku'), 'name': u.get('name'), 'qty': u.get('qty',1), 'grade': u.get('grade'), 'expires_at': u.get('expires_at'), 'cost': u.get('cost'), 'list_price': u.get('list_price')} for u in found]}
