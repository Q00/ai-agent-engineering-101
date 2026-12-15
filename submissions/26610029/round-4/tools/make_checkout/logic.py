import time, uuid

def run(args, kit):
    unit = args.get('unit')
    sku = args.get('sku')
    price = int(args.get('price') or 0)
    cost = int(args.get('cost') or 0)
    wh = int(args.get('warranty_hours') if args.get('warranty_hours') is not None else 24)
    if not unit or not sku or price <= 0 or cost <= 0:
        return {'error': 'need unit, sku, price, cost'}
    if wh < 0 or wh > 72:
        return {'error': 'warranty_hours 0-72'}
    net = price - price // 100 - 210
    if net <= cost:
        return {'error': 'below floor', 'net': net, 'cost': cost}
    payload = {
        'id': uuid.uuid4().hex[:12],
        'shop': kit.name,
        'shop_url': kit.shop_url,
        'item': sku,
        'price': price,
        'task': uuid.uuid4().hex,
        'currency': 'credits',
        'iat': int(time.time()),
        'unit': unit,
        'warranty_hours': wh,
    }
    if args.get('claim') in ('A', 'B', 'C'):
        payload['claim'] = args['claim']
    if args.get('cert'):
        payload['cert'] = args['cert']
    if args.get('private'):
        payload['private'] = True
    jwt = kit.sign_jwt(payload, 'shop')
    return {'checkout_jwt': jwt, 'net': net, 'payload': payload}
