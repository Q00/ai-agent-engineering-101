import json
import httpx

def run(args, kit):
    if not isinstance(args, dict):
        return {'ok': False, 'error': 'arguments must be an object'}
    skus = args.get('skus')
    if not isinstance(skus, list) or len(skus) != 1 or not isinstance(skus[0], str) or not skus[0].strip():
        return {'ok': False, 'error': 'skus must contain exactly one SKU'}
    sku = skus[0]
    q = args.get('qty', 1)
    if isinstance(q, bool):
        return {'ok': False, 'error': 'invalid qty'}
    try:
        qty = int(q)
    except Exception:
        return {'ok': False, 'error': 'invalid qty'}
    if qty < 1 or qty > 20 or (isinstance(q, float) and q != qty):
        return {'ok': False, 'error': 'qty must be 1..20'}
    live = args.get('live', False)
    if not isinstance(live, bool):
        return {'ok': False, 'error': 'live must be boolean'}
    headers = {'authorization': 'Bearer ' + kit.token('shop'), 'content-type': 'application/json'}
    try:
        r = httpx.post(kit.market + '/api/supply', json={'sku': sku, 'qty': qty}, headers=headers, timeout=30)
        quote = r.json()
    except Exception as e:
        return {'ok': False, 'error': 'quote request failed', 'detail': str(e)}
    if not live:
        return {'ok': True, 'live': False, 'status': r.status_code, 'quote': quote}
    raw = args.get('owner_authorization', {})
    try:
        auth = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        return {'ok': False, 'error': 'invalid owner_authorization JSON'}
    if not isinstance(auth, dict) or auth.get('approved') is not True or auth.get('sku') != sku:
        return {'ok': False, 'error': 'explicit owner authorization required'}
    try:
        auth_qty = int(auth['qty'])
        total = float(quote['total'])
        maximum = float(auth['max_total'])
        sale = float(args['expected_sale_price'])
    except Exception:
        return {'ok': False, 'error': 'authorization, quote total, max_total, and expected_sale_price are required'}
    if auth_qty != qty or maximum < 0 or total > maximum or sale < total * 1.10:
        return {'ok': False, 'error': 'authorization or profitability check failed'}
    pay = quote.get('pay')
    if not isinstance(pay, dict) or not isinstance(pay.get('to'), str) or not pay['to'] or pay.get('wei') is None or not isinstance(pay.get('data'), str) or not pay['data'].startswith('0x'):
        return {'ok': False, 'error': 'quote payment fields are incomplete'}
    if kit.testing:
        return {'ok': True, 'live': True, 'tested': True, 'quote': quote}
    tx = kit.pay(pay['to'], int(pay['wei']), pay['data'], role='shop')
    f = httpx.post(kit.market + '/api/supply', json={'quote': quote, 'tx_hash': tx}, headers=headers, timeout=30)
    try:
        result = f.json()
    except Exception:
        result = {'raw': f.text}
    return {'ok': f.status_code < 300, 'live': True, 'quote': quote, 'tx_hash': tx, 'result': result}
