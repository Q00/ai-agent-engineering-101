import httpx

def run(args, kit):
    maxp = int(args.get('max_price', 40000))
    minp = int(args.get('min_price', 0))
    cat = args.get('category_contains')
    limit = int(args.get('limit', 30))
    r = httpx.get(kit.market.rstrip('/') + '/api/catalog', timeout=40)
    items = r.json()
    out = []
    for it in items:
        if it.get('kind') != 'goods':
            continue
        p = it.get('list_price', 0)
        if p < minp or p > maxp:
            continue
        if cat and cat not in it.get('category', ''):
            continue
        out.append({'sku': it['sku'], 'name': it['name'][:40], 'category': it['category'], 'list_price': p})
    out.sort(key=lambda x: x['list_price'])
    return {'total_matches': len(out), 'items': out[:limit]}
