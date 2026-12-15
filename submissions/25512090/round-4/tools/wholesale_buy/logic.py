import httpx

def run(args, kit):
    sku = str(args.get('sku', '')).strip()
    qty = int(args.get('qty', 0))
    max_total = int(args.get('max_total', 0))
    if not sku or qty < 1 or qty > 20 or max_total <= 0:
        return {'ok': False, 'error': 'need sku, qty 1-20, max_total > 0'}
    base = kit.market.rstrip('/')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    with httpx.Client(timeout=30) as c:
        inv = c.get(base + '/api/inventory', headers=headers)
        balance = inv.json().get('balance') if inv.status_code == 200 else None
        q = c.post(base + '/api/supply', headers=headers, json={'sku': sku, 'qty': qty})
        if q.status_code != 402:
            return {'ok': False, 'stage': 'quote', 'status': q.status_code, 'body': q.text[:300], 'balance': balance}
        quote_j = q.json()
        total = int(quote_j.get('total', 0))
        if total > max_total:
            return {'ok': False, 'stage': 'quote_over_limit', 'total': total, 'max_total': max_total, 'balance': balance}
        pay = quote_j['pay']
        tx = kit.pay(pay['to'], int(pay['wei']), pay.get('data', '0x'), role='shop')
        tx_hash = tx.get('tx_hash') if isinstance(tx, dict) else tx
        r = c.post(base + '/api/supply', headers=headers, json={'quote': quote_j.get('quote'), 'tx_hash': tx_hash})
        if r.status_code != 200:
            return {'ok': False, 'stage': 'settle', 'status': r.status_code, 'body': r.text[:300], 'tx_hash': tx_hash, 'quote': quote_j.get('quote'), 'note': 'paid already; do not pay again, retry settle with this quote'}
        out = r.json()
        return {'ok': True, 'total': out.get('total', total), 'units': out.get('units'), 'balance_before': balance}
