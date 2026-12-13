import httpx, json

def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)

def run(args, kit):
    skus = args.get('skus')
    if isinstance(skus, str):
        skus = [skus]
    if not isinstance(skus, list) or len(skus) != 1 or not isinstance(skus[0], str) or not skus[0].strip():
        return {'ok': False, 'error': 'skus must contain exactly one SKU'}
    sku = skus[0].strip()
    qty = args.get('qty', 1)
    if not isinstance(qty, int) or isinstance(qty, bool) or not 1 <= qty <= 20:
        return {'ok': False, 'error': 'qty must be integer from 1 to 20'}
    url = kit.market + '/api/supply'
    headers = {'authorization': 'Bearer ' + kit.token('shop'), 'content-type': 'application/json'}
    try:
        r = httpx.post(url, headers=headers, json={'sku': sku, 'qty': qty}, timeout=180)
        body = r.json()
    except Exception as e:
        return {'ok': False, 'error': 'quote request failed', 'detail': str(e)}
    if r.status_code not in (200, 402):
        return {'ok': False, 'status': r.status_code, 'response': body}
    if args.get('live') is not True:
        return {'ok': True, 'mode': 'quote', 'status': r.status_code, 'quote': body}
    raw = args.get('owner_authorization')
    if not isinstance(raw, str):
        return {'ok': False, 'error': 'owner authorization required'}
    try:
        auth = json.loads(raw)
    except Exception:
        return {'ok': False, 'error': 'owner_authorization must be JSON'}
    if not isinstance(auth, dict) or auth.get('sku') != sku or auth.get('qty') != qty:
        return {'ok': False, 'error': 'authorization does not match SKU and qty'}
    total, cap, sale, pay = body.get('total'), auth.get('max_total'), args.get('expected_sale_price'), body.get('pay')
    if not _num(total) or total <= 0 or not _num(cap) or cap <= 0 or total > cap:
        return {'ok': False, 'error': 'total exceeds authorization', 'total': total, 'max_total': cap}
    if not _num(sale) or sale < total * 1.10:
        return {'ok': False, 'error': 'insufficient expected margin', 'total': total, 'expected': sale}
    if not isinstance(body.get('quote'), str) or not isinstance(pay, dict) or not isinstance(pay.get('to'), str) or not _num(pay.get('wei')) or int(pay.get('wei')) <= 0 or not isinstance(pay.get('data'), str) or not pay.get('data'):
        return {'ok': False, 'error': 'invalid quote payment fields', 'quote': body}
    try:
        tx = kit.pay(pay['to'], int(pay['wei']), pay['data'], role='shop')
        confirm = httpx.post(url, headers=headers, json={'quote': body['quote'], 'tx_hash': tx}, timeout=180)
        try:
            result = confirm.json()
        except Exception:
            result = {'raw': confirm.text}
        return {'ok': confirm.status_code < 300, 'mode': 'live', 'status': confirm.status_code, 'tx_hash': tx, 'result': result}
    except Exception as e:
        return {'ok': False, 'error': 'payment or confirmation failed', 'detail': str(e)}
