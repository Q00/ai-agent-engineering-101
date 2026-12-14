import json
import httpx

def run(args, kit):
    if not isinstance(args, dict):
        return {'ok': False, 'error': 'arguments must be an object'}
    skus = args.get('skus')
    if not isinstance(skus, list) or len(skus) != 1 or not isinstance(skus[0], str) or not skus[0].strip():
        return {'ok': False, 'error': 'skus must contain exactly one SKU'}
    sku = skus[0].strip()
    raw_qty = args.get('qty', 1)
    if isinstance(raw_qty, bool) or not isinstance(raw_qty, int):
        return {'ok': False, 'error': 'qty must be an integer'}
    qty = raw_qty
    if qty < 1 or qty > 20:
        return {'ok': False, 'error': 'qty must be 1..20'}
    live = args.get('live', False)
    if not isinstance(live, bool):
        return {'ok': False, 'error': 'live must be boolean'}
    headers = {'authorization': 'Bearer ' + kit.token('shop'), 'content-type': 'application/json'}
    try:
        response = httpx.post(kit.market + '/api/supply', json={'sku': sku, 'qty': qty}, headers=headers, timeout=30)
        quote = response.json()
    except Exception as exc:
        return {'ok': False, 'error': 'quote request failed', 'detail': str(exc)}
    if not live:
        return {'ok': True, 'live': False, 'status': response.status_code, 'quote': quote}
    authorization = args.get('owner_authorization', {})
    try:
        authorization = json.loads(authorization) if isinstance(authorization, str) else authorization
    except Exception:
        return {'ok': False, 'error': 'invalid owner_authorization JSON'}
    if not isinstance(authorization, dict) or authorization.get('approved') is not True or authorization.get('sku') != sku:
        return {'ok': False, 'error': 'explicit owner authorization required'}
    try:
        authorized_qty = authorization['qty']
        maximum = float(authorization['max_total'])
        total = float(quote['total'])
        sale_price = float(args['expected_sale_price'])
    except Exception:
        return {'ok': False, 'error': 'authorization, quote total, max_total, and expected_sale_price are required'}
    if isinstance(authorized_qty, bool) or not isinstance(authorized_qty, int) or authorized_qty != qty or maximum < 0 or total > maximum or sale_price < total * 1.10:
        return {'ok': False, 'error': 'authorization or profitability check failed'}
    payment = quote.get('pay')
    if (not isinstance(payment, dict) or not isinstance(payment.get('to'), str) or not payment['to'] or payment.get('wei') is None or not isinstance(payment.get('data'), str) or not payment['data'].startswith('0x')):
        return {'ok': False, 'error': 'quote payment fields are incomplete'}
    if kit.testing:
        return {'ok': True, 'live': True, 'tested': True, 'quote': quote}
    tx_hash = kit.pay(payment['to'], int(payment['wei']), payment['data'], role='shop')
    try:
        confirmation = httpx.post(kit.market + '/api/supply', json={'quote': quote, 'tx_hash': tx_hash}, headers=headers, timeout=30)
        result = confirmation.json()
    except Exception as exc:
        return {'ok': False, 'live': True, 'quote': quote, 'tx_hash': tx_hash, 'error': 'confirmation failed', 'detail': str(exc)}
    return {'ok': confirmation.status_code < 300, 'live': True, 'quote': quote, 'tx_hash': tx_hash, 'result': result}
