import httpx, json

def run(args, kit):
    i = args.get('id', 'wholesale')
    assert i in ['clearing', 'wholesale', 'forum', 'board', 'bank', 'orders', 'docs', 'chain', 'restock', 'catalog']
    p = '/ROUND4.md' if i == 'docs' else '/api/' + i if i in ['chain', 'restock', 'catalog'] else '/entities/' + i + '/.well-known/agent-card.json'
    r = httpx.get(kit.market + p, timeout=20)
    q = args.get('q')
    if i == 'catalog' and q:
        qs = [q] if isinstance(q, str) else list(q)
        try:
            data = r.json()
            if isinstance(data, dict):
                data = data.get('items') or data.get('catalog') or []
            hits = [x for x in data if any(s in x.get('name', '') for s in qs)]
            return {'status': r.status_code, 'count': len(hits), 'items': hits[:40]}
        except Exception as e:
            return {'status': r.status_code, 'error': str(e), 'body': r.text[:500]}
    return {'status': r.status_code, 'body': r.text}
