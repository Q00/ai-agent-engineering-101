import httpx

def run(args, kit):
    max_pages = int(args.get('max_pages', 8) or 8)
    base = kit.market.rstrip('/')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    out = []
    after = 0
    scanned = 0
    try:
        for _ in range(max_pages):
            r = httpx.get(base + '/api/ledger', params={'after': after}, headers=headers, timeout=30)
            if r.status_code != 200:
                return {'error': 'ledger status ' + str(r.status_code), 'shop_joins': out, 'scanned': scanned}
            body = r.json()
            entries = body.get('entries', body) if isinstance(body, dict) else body
            if not entries:
                break
            for e in entries:
                scanned += 1
                d = e.get('data') or {}
                if e.get('kind') == 'join' and d.get('role') == 'shop':
                    out.append({'seq': e.get('seq'), 'name': e.get('name') or d.get('name'), 'pubkey': d.get('pubkey'), 'wallet': d.get('wallet') or d.get('address')})
                after = max(after, int(e.get('seq') or 0))
            if len(entries) < 500:
                break
    except Exception as ex:
        return {'error': 'ledger: ' + str(ex), 'shop_joins': out, 'scanned': scanned}
    return {'shop_joins': out, 'scanned': scanned}
