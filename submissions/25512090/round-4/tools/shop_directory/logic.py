import httpx

def run(args, kit):
    max_pages = int(args.get('max_pages', 8) or 8)
    base = kit.market.rstrip('/')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    try:
        r = httpx.get(base + '/api/agents', headers=headers, timeout=30)
        if r.status_code != 200:
            return {'error': 'agents status ' + str(r.status_code)}
        body = r.json()
        raw = body.get('agents', body) if isinstance(body, dict) else body
        shops = []
        for a in raw or []:
            if 'shop' in (a.get('roles') or []):
                shops.append({'name': a.get('name'), 'card': a.get('card'), 'owner': a.get('owner')})
    except Exception as e:
        return {'error': 'agents: ' + str(e)}
    shop_names = set(s['name'] for s in shops)
    shop_joins = []
    after = 0
    scanned = 0
    try:
        for _ in range(max_pages):
            r = httpx.get(base + '/api/ledger', params={'after': after}, headers=headers, timeout=30)
            if r.status_code != 200:
                return {'error': 'ledger status ' + str(r.status_code), 'shops': shops}
            body = r.json()
            entries = body.get('entries', body) if isinstance(body, dict) else body
            if not entries:
                break
            for e in entries:
                scanned += 1
                d = e.get('data') or {}
                if e.get('kind') == 'join' and d.get('role') == 'shop':
                    nm = e.get('name') or e.get('agent') or d.get('name')
                    if nm in shop_names or not shop_names:
                        shop_joins.append({'seq': e.get('seq'), 'name': nm, 'data': d})
                after = max(after, int(e.get('seq') or 0))
            if len(entries) < 500:
                break
    except Exception as ex:
        return {'error': 'ledger: ' + str(ex), 'shops': shops, 'shop_joins': shop_joins}
    return {'shops': shops, 'scanned': scanned, 'shop_joins': shop_joins}
