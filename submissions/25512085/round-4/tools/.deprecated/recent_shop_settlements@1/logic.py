import httpx

def run(args, kit):
    after = int(args.get('after', -500))
    if kit.testing:
        return {'ok': True, 'entries': [], 'count': 0}
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/ledger', params={'after': after}, headers=headers, timeout=15)
    r.raise_for_status()
    data = r.json()
    rows = data.get('entries', data.get('ledger', data if isinstance(data, list) else []))
    if not isinstance(rows, list):
        rows = []
    mine = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        if row.get('shop') == kit.name or row.get('seller') == kit.name or row.get('payee') == kit.shop_url:
            mine.append(row)
    return {'ok': True, 'entries': mine[-100:], 'count': len(mine)}
