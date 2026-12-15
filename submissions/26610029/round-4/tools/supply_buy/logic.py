import httpx

def run(args, kit):
    sku = args.get('sku')
    qty = int(args.get('qty') or 1)
    if not sku or qty < 1 or qty > 20:
        return {'error': 'need sku and qty 1-20'}
    if kit.testing:
        return {'tested': True}
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.post(kit.market + '/api/supply', json={'sku': sku, 'qty': qty}, headers=h, timeout=30)
    if r.status_code != 402:
        return {'status': r.status_code, 'text': r.text[:2000]}
    q = r.json()
    pay = q.get('pay') or {}
    data = pay.get('data') or '0x'
    tx = kit.pay(pay['to'], int(pay['wei']), data, role='shop')
    r2 = httpx.post(kit.market + '/api/supply', json={'quote': q.get('quote'), 'tx_hash': tx}, headers=h, timeout=60)
    try:
        return {'status': r2.status_code, 'quote_total': q.get('total'), 'data': r2.json()}
    except Exception:
        return {'status': r2.status_code, 'text': r2.text[:2000]}
