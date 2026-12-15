import httpx

def run(args, kit):
    sku = str(args.get('sku', '')).strip()
    qty = int(args.get('qty', 1))
    if not sku or qty < 1 or qty > 20:
        return {'ok': False, 'error': 'need sku and qty 1-20'}
    base = kit.market.rstrip('/')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    with httpx.Client(timeout=30) as c:
        inv = c.get(base + '/api/inventory', headers=headers)
        balance = inv.json().get('balance') if inv.status_code == 200 else None
        q = c.post(base + '/api/supply', headers=headers, json={'sku': sku, 'qty': qty})
        if q.status_code != 402:
            return {'ok': False, 'stage': 'quote', 'status': q.status_code, 'body': q.text[:300], 'balance': balance}
        j = q.json()
        pay = j.get('pay', {})
        return {'ok': True, 'total': j.get('total'), 'goods': j.get('goods'), 'storage': j.get('storage'), 'pay_to': pay.get('to'), 'pay_wei': pay.get('wei'), 'balance': balance, 'note': 'quote only, no transfer sent'}
