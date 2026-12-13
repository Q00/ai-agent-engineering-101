import json
import httpx


def num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def run(args, kit):
    skus = args.get('skus')
    qty = args.get('qty')
    if not isinstance(skus, list) or len(skus) != 1 or not isinstance(skus[0], str) or not skus[0]:
        return {'ok': False, 'error': 'exactly one SKU required'}
    if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1 or qty > 20:
        return {'ok': False, 'error': 'qty must be 1..20'}
    sku = skus[0]
    headers = {'authorization': 'Bearer ' + kit.token('shop'), 'content-type': 'application/json'}
    with httpx.Client(timeout=60) as client:
        response = client.post(kit.market + '/api/supply', headers=headers, json={'sku': sku, 'qty': qty})
    try:
        quote = response.json()
    except Exception:
        quote = {'raw': response.text}
    if args.get('live') is not True:
        return {'ok': True, 'mode': 'quote', 'status': response.status_code, 'quote': quote}
    if response.status_code >= 400:
        return {'ok': False, 'error': 'quote request failed', 'status': response.status_code, 'quote': quote}
    approval = args.get('owner_authorization')
    if isinstance(approval, str):
        try:
            approval = json.loads(approval)
        except Exception:
            return {'ok': False, 'error': 'invalid authorization JSON'}
    if not isinstance(approval, dict) or approval.get('approved') is not True or approval.get('sku') != sku or approval.get('qty') != qty:
        return {'ok': False, 'error': 'matching owner approval required', 'quote': quote}
    total = quote.get('total')
    limit = approval.get('max_total')
    sale = args.get('expected_sale_price')
    if not num(total) or not num(limit) or total < 0 or total > limit:
        return {'ok': False, 'error': 'invalid or excessive total', 'quote': quote}
    if not num(sale) or sale <= total * 1.10:
        return {'ok': False, 'error': 'sale price must exceed cost by 10%', 'total': total}
    payment = quote.get('pay')
    if (not isinstance(payment, dict) or not isinstance(payment.get('to'), str) or not isinstance(payment.get('data'), str) or not num(payment.get('wei')) or payment['wei'] < 0):
        return {'ok': False, 'error': 'payment fields missing or invalid'}
    tx_hash = '0x' + '0' * 64 if kit.testing else kit.pay(payment['to'], int(payment['wei']), payment['data'], role='shop')
    with httpx.Client(timeout=60) as client:
        final = client.post(kit.market + '/api/supply', headers=headers, json={'quote': quote.get('quote'), 'tx_hash': tx_hash})
    try:
        result = final.json()
    except Exception:
        result = {'raw': final.text}
    return {'ok': final.is_success, 'mode': 'purchase', 'total': total, 'tx_hash': tx_hash, 'result': result}
