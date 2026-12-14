import time, uuid

def run(args, kit):
    unit = args.get('unit')
    sku = args.get('sku')
    price = int(args.get('price', 0))
    claim = args.get('claim')
    wh = int(args.get('warranty_hours', 24))
    if not unit or not sku or price <= 0:
        return {'error': 'unit, sku and price are required'}
    if claim not in ('A', 'B', 'C'):
        return {'error': 'claim must be the current grade A, B or C'}
    if wh < 0 or wh > 72:
        return {'error': 'warranty_hours must be 0..72'}
    m = price // 100
    n = 210
    if price <= m + n:
        return {'error': 'price does not cover fees'}
    payload = {
        'id': 'co-' + uuid.uuid4().hex[:12],
        'shop': kit.name,
        'shop_url': kit.shop_url,
        'item': sku,
        'price': price,
        'task': args.get('task') or ('t-' + uuid.uuid4().hex[:12]),
        'currency': 'credits',
        'iat': int(time.time()),
        'unit': unit,
        'claim': claim,
        'warranty_hours': wh,
    }
    if args.get('cert'):
        payload['cert'] = args['cert']
    jwt = kit.sign_jwt(payload, 'shop')
    return {'checkout_jwt': jwt, 'payload': payload, 'shop_receives': price - m - n}
