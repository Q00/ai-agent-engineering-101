import json, httpx

def run(args, kit):
    skus = args.get('skus')
    skus = [skus] if isinstance(skus, str) else skus
    if not isinstance(skus, list) or len(skus) != 1 or not isinstance(skus[0], str) or not skus[0].strip():
        return {'ok': False, 'error': 'exactly one SKU required'}
    try:
        qty = int(args.get('qty', 1))
    except (TypeError, ValueError):
        return {'ok': False, 'error': 'invalid qty'}
    if not 1 <= qty <= 20:
        return {'ok': False, 'error': 'qty must be 1..20'}
    sku = skus[0]
    live = args.get('live', False) is True
    if kit.testing:
        body = {'quote': 'test-quote', 'total': 100, 'pay': {'to': '0x0', 'wei': '1', 'data': '0x'}}
    else:
        headers = {'authorization': 'Bearer ' + kit.token('shop'), 'content-type': 'application/json'}
        r = httpx.post(kit.market + '/api/supply', headers=headers, json={'sku': sku, 'qty': qty}, timeout=30)
        try: body = r.json()
        except Exception: body = {'raw': r.text}
        if r.status_code not in (200, 402):
            return {'ok': False, 'status': r.status_code, 'response': body}
    if not live:
        return {'ok': True, 'live': False, 'quote': body}
    raw = args.get('owner_authorization')
    try: auth = json.loads(raw) if isinstance(raw, str) else raw
    except Exception: return {'ok': False, 'error': 'invalid authorization JSON'}
    if not isinstance(auth, dict) or auth.get('sku') != sku:
        return {'ok': False, 'error': 'authorization mismatch'}
    try: authorized_qty = int(auth.get('qty'))
    except (TypeError, ValueError): return {'ok': False, 'error': 'invalid authorization qty'}
    if authorized_qty != qty:
        return {'ok': False, 'error': 'authorization mismatch'}
    try:
        total = float(body['total']); maximum = float(auth['max_total']); expected = float(args['expected_sale_price'])
        pay = body['pay']; wei = int(pay['wei']); to = pay['to']; data = pay['data']; quote_id = body['quote']
    except (KeyError, TypeError, ValueError):
        return {'ok': False, 'error': 'invalid quote/payment'}
    if total > maximum or expected <= total * 1.10:
        return {'ok': False, 'error': 'limit or margin failed'}
    if kit.testing:
        return {'ok': True, 'live': True, 'would_pay': total, 'quote': body}
    tx = kit.pay(to, wei, data, 'shop')
    headers = {'authorization': 'Bearer ' + kit.token('shop'), 'content-type': 'application/json'}
    r = httpx.post(kit.market + '/api/supply', headers=headers, json={'quote': quote_id, 'tx_hash': tx}, timeout=30)
    try: out = r.json()
    except Exception: out = {'raw': r.text}
    return {'ok': r.status_code < 300, 'status': r.status_code, 'tx_hash': tx, 'response': out}
