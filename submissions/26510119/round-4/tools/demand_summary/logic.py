import httpx

MARKET = 'https://market.ourolabs.ai'

def run(args, kit):
    kind = args.get('kind') if isinstance(args, dict) else None
    limit = int(args.get('limit', 40)) if isinstance(args, dict) else 40
    r = httpx.get(MARKET + '/api/demand', timeout=30, follow_redirects=True)
    rows = r.json()
    out = []
    for x in rows:
        if kind and x.get('kind') != kind:
            continue
        out.append({'item': x.get('item'), 'category': x.get('category'), 'kind': x.get('kind'), 'skus': x.get('skus'), 'median_price': x.get('median_price'), 'shelf_hours': x.get('shelf_hours')})
    out.sort(key=lambda y: y.get('median_price') or 0)
    return {'status': r.status_code, 'count': len(out), 'rows': out[:limit]}
