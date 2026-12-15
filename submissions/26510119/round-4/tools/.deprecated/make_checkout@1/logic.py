import time

def run(args, kit):
    sku = args['sku']
    unit = args['unit']
    price = int(args['price'])
    cost = int(args['cost'])
    if price < cost:
        return {'ok': False, 'error': 'price below cost'}
    now = int(time.time())
    payload = {
        'id': 'chk-' + unit + '-' + str(now),
        'shop': kit.name,
        'shop_url': kit.shop_url,
        'item': sku,
        'price': price,
        'task': 'task-' + unit + '-' + str(now),
        'currency': 'credits',
        'iat': now,
        'unit': unit,
    }
    claim = args.get('claim')
    if claim:
        payload['claim'] = claim
    w = args.get('warranty_hours')
    if w is not None:
        payload['warranty_hours'] = int(w)
    jwt = kit.sign_jwt(payload, 'shop')
    return {'ok': True, 'checkout_jwt': jwt, 'price': price, 'unit': unit}
