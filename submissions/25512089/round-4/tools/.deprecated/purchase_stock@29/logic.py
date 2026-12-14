import json
import httpx

def run(args, kit):
    skus = args.get('skus')
    qty = args.get('qty')
    if not isinstance(skus, list) or len(skus) != 1 or not isinstance(skus[0], str) or not skus[0]:
        return {'ok': False, 'error': 'exactly one SKU required'}
    if not isinstance(qty, int) or isinstance(qty, bool) or not 1 <= qty <= 20:
        return {'ok': False, 'error': 'qty must be 1..20'}
    sku = skus[0]
    headers = {'authorization': 'Bearer ' + kit.token('shop'), 'content-type': 'application/json'}
    with httpx.Client(timeout=60) as c:
        r = c.post(kit.market + '/api/supply', headers=headers, json={'sku': sku, 'qty': qty})
    try:
        quote = r.json()
    except Exception:
        quote = {'raw': r.text}
    if not args.get('live', False):
        return {'ok': True, 'mode': 'quote', 'status': r.status_code, 'quote': quote}
    if r.status_code >= 400:
        return {'ok': False, 'error': 'quote request failed', 'status': r.status_code, 'quote': quote}
    approval = args.get('owner_authorization')
    if isinstance(approval, str):
        try: approval = json.loads(approval)
        except Exception: return {'ok': False, 'error': 'invalid authorization JSON'}
    if not isinstance(approval, dict) or approval.get('approved') is not True or approval.get('sku') != sku or approval.get('qty') != qty:
        return {'ok': False, 'error': 'matching owner approval required', 'quote': quote}
    total = quote.get('total'); limit = approval.get('max_total'); sale = args.get('expected_sale_price')
    nums = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    if not nums(total) or not nums(limit) or total < 0 or total > limit:
        return {'ok': False, 'error': 'invalid or excessive total', 'quote': quote}
    if not nums(sale) or sale <= total * 1.10:
        return {'ok': False, 'error': 'sale price must exceed cost by 10%', 'total': total}
    pay = quote.get('pay')
    if not isinstance(pay, dict) or not isinstance(pay.get('to'), str) or not isinstance(pay.get('data'), str) or not nums(pay.get('wei')) or pay['wei'] < 0:
        return {'ok': False, 'error': 'payment fields missing or invalid'}
    tx = '0x' + '0' * 64 if kit.testing else kit.pay(pay['to'], int(pay['wei']), pay['data'], 'shop')
    with httpx.Client(timeout=60) as c:
        f = c.post(kit.market + '/api/supply', headers=headers, json={'quote': quote.get('quote'), 'tx_hash': tx})
    try: result = f.json()
    except Exception: result = {'raw': f.text}
    return {'ok': f.is_success, 'mode': 'purchase', 'total': total, 'tx_hash': tx, 'result': result}
