import httpx


def run(args, kit):
    sku = args['sku']
    qty = int(args.get('qty', 1))
    if not 1 <= qty <= 20:
        return {'error': 'qty must be between 1 and 20'}
    max_total = int(args['max_total']) if 'max_total' in args else None
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    url = kit.market + '/api/supply'
    with httpx.Client(timeout=10 if kit.testing else 30) as client:
        response = client.post(url, headers=headers, json={'sku': sku, 'qty': qty})
        if response.status_code != 402:
            return {'status': response.status_code, 'body': response.text}
        quote = response.json()
        if args.get('quote_only'):
            return {'quote': quote, 'paid': False}
        if max_total is not None and quote['total'] > max_total:
            return {'quote': quote, 'paid': False, 'reason': 'max_total exceeded'}
        pay = quote['pay']
        tx = kit.pay(pay['to'], int(pay['wei']), pay.get('data', '0x'), 'shop')
        confirmation = client.post(url, headers=headers, json={'quote': quote['quote'], 'tx_hash': tx})
        body = confirmation.json() if confirmation.headers.get('content-type', '').startswith('application/json') else confirmation.text
        return {'quote': quote, 'tx_hash': tx, 'confirmation': body, 'status': confirmation.status_code}
