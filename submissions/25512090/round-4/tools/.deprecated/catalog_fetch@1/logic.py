import httpx

def run(args, kit):
    limit = int(args.get('limit', 20))
    r = httpx.get(kit.market.rstrip('/') + '/api/catalog', timeout=30)
    r.raise_for_status()
    data = r.json()
    items = data.get('catalog', []) if isinstance(data, dict) else data
    kw = args.get('category_contains')
    rows = []
    for it in items:
        cat = it.get('category') or ''
        if kw and kw not in cat:
            continue
        rows.append({'sku': it.get('sku'), 'name': it.get('name'), 'category': cat, 'kind': it.get('kind'), 'list_price': it.get('list_price'), 'shelf_hours': it.get('shelf_hours')})
    rows.sort(key=lambda x: x['list_price'] or 0)
    return {'count': len(rows), 'rows': rows[:limit]}
