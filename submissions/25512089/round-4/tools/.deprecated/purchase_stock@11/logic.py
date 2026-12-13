import httpx

def run(args, kit):
    skus = args.get('skus')
    qty = args.get('qty')
    live = args.get('live', False)
    if not isinstance(skus, list) or len(skus) != 1 or not isinstance(skus[0], str) or not skus[0].strip():
        return {'ok': False, 'error': 'invalid skus'}
    if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1 or qty > 20:
        return {'ok': False, 'error': 'invalid qty'}
    if not isinstance(live, bool):
        return {'ok': False, 'error': 'invalid live'}
    headers = {'authorization': 'Bearer ' + kit.token('shop'), 'content-type': 'application/json'}
    try:
        r = httpx.post(kit.market + '/api/supply', json={'sku': skus[0], 'qty': qty}, headers=headers, timeout=60)
        quote = r.json()
    except Exception as e:
        return {'ok': False, 'error': str(e)}
    if r.status_code != 402:
        return {'ok': False, 'status': r.status_code, 'json': quote}
    if not live:
        return {'ok': True, 'live': False, 'quote': quote}
    auth = args.get('owner_authorization')
    total = quote.get('total')
    payment = quote.get('pay')
    sale = args.get('expected_sale_price')
    if not isinstance(auth, dict) or auth.get('approved') is not True:
        return {'ok': False, 'error': 'owner authorization required', 'quote': quote}
    if not isinstance(total, (int, float)) or isinstance(total, bool) or total <= 0:
        return {'ok': False, 'error': 'invalid total', 'quote': quote}
    if not isinstance(payment, dict) or not isinstance(payment.get('to'), str) or not isinstance(payment.get('data'), str) or not isinstance(payment.get('wei'), int):
        return {'ok': False, 'error': 'invalid payment fields', 'quote': quote}
    if auth.get('sku') not in (None, skus[0]) or auth.get('qty') not in (None, qty) or not isinstance(auth.get('max_total'), (int, float)) or total > auth['max_total']:
        return {'ok': False, 'error': 'authorization mismatch', 'quote': quote}
    if not isinstance(sale, (int, float)) or isinstance(sale, bool) or sale <= total * 1.1:
        return {'ok': False, 'error': 'ROI below 10 percent', 'quote': quote}
    try:
        tx = '0x' + '0' * 64 if kit.testing else kit.pay(payment['to'], payment['wei'], payment['data'], role='shop')
    except Exception as e:
        return {'ok': False, 'error': 'payment failed: ' + str(e), 'quote': quote}
    if not isinstance(tx, str) or not tx.startswith('0x'):
        return {'ok': False, 'error': 'payment failed', 'quote': quote}
    try:
        confirm = httpx.post(kit.market + '/api/supply', json={'quote': quote.get('quote'), 'tx_hash': tx}, headers=headers, timeout=60)
        result = confirm.json()
    except Exception as e:
        return {'ok': False, 'error': str(e), 'tx_hash': tx}
    return {'ok': confirm.status_code < 300, 'live': True, 'status': confirm.status_code, 'result': result, 'tx_hash': tx}
