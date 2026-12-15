import json

def run(args, kit):
    max_pages = int(args.get('max_pages', 4) or 4)
    base = kit.market.rstrip('/')
    tok = kit.token('shop')
    headers = {'authorization': 'Bearer ' + tok}
    import httpx
    try:
        r = httpx.get(base + '/api/agents', headers=headers, timeout=30)
        agents = r.json() if r.status_code == 200 else {'status': r.status_code, 'text': r.text[:300]}
    except Exception as e:
        return {'error': 'agents: ' + str(e)}
    shop_joins = []
    after = 0
    scanned = 0
    try:
        for _ in range(max_pages):
            r = httpx.get(base + '/api/ledger', params={'after': after}, headers=headers, timeout=30)
            if r.status_code != 200:
                return {'error': 'ledger status ' + str(r.status_code), 'agents': agents}
            body = r.json()
            entries = body.get('entries', body) if isinstance(body, dict) else body
            if not entries:
                break
            for e in entries:
                scanned += 1
                d = e.get('data') or {}
                if e.get('kind') == 'join' and d.get('role') == 'shop':
                    shop_joins.append({'seq': e.get('seq'), 'name': e.get('name') or e.get('agent') or d.get('name'), 'data': d})
                after = max(after, int(e.get('seq') or 0))
            if len(entries) < 500:
                break
    except Exception as ex:
        return {'error': 'ledger: ' + str(ex), 'agents': agents, 'shop_joins': shop_joins}
    return {'agents': agents, 'scanned': scanned, 'shop_joins': shop_joins}
