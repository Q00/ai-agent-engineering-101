import time

def run(args, kit):
    payload = {'sub': kit.address('shop'), 'sku': 'PROBE', 'unit_id': 'probe-unit', 'price': 1, 'until': int(time.time()) + 120}
    jwt = kit.sign_jwt(payload, 'shop')
    return {'reply': '검증용 견적입니다.', 'data': {'checkout_jwt': jwt, 'unit_id': 'probe-unit'}, 'state': 'completed'}
