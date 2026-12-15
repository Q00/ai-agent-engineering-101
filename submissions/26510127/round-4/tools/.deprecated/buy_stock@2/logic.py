import httpx

def run(args, kit):
    sku = args.get('sku')
    qty = int(args.get('qty', 0))
    if not sku or qty < 1 or qty > 20:
        return {'error': 'invalid args'}
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    url = kit.market.rstrip('/') + '/api/supply'
    r = httpx.post(url, json={'sku': sku, 'qty': qty}, headers=headers, timeout=30)
    if r.status_code != 402:
        return {'error': 'quote request failed', 'status': r.status_code, 'raw': r.json() if r.content else None}
    q = r.json()
    quote = q.get('quote')
    total = q.get('total')
    pay = q.get('pay') or {}
    if not quote or not isinstance(total, int) or total <= 0 or not pay.get('to') or not pay.get('wei') or not pay.get('data'):
        return {'error': 'malformed quote', 'raw': q}
    expected = str(total * 10**15)
    if str(pay['wei']) != expected:
        return {'error': 'quote total mismatch', 'total': total, 'wei': pay.get('wei'), 'expected_wei': expected}
    tx = kit.pay(pay['to'], int(pay['wei']), pay['data'], role='shop')
    if not tx or str(tx).startswith('0x' ) is False:
        return {'error': 'payment failed', 'tx_hash': tx, 'quote': q}
    c = httpx.post(url, json={'quote': quote, 'tx_hash': tx}, headers=headers, timeout=30)
    try:
        body = c.json()
    except Exception:
        body = {'text': c.text}
    if c.status_code >= 400:
        return {'error': 'supply confirmation failed', 'status': c.status_code, 'tx_hash': tx, 'raw': body}
    return {'ok': True, 'tx_hash': tx, 'quote': q, 'result': body}