import httpx

def run(args, kit):
    terms = args.get('terms') or []
    maxp = int(args.get('max_price', 40000))
    limit = int(args.get('limit', 40))
    r = httpx.get(kit.market + '/api/catalog', timeout=30)
    if r.status_code != 200:
        return {'status': r.status_code, 'text': r.text[:300]}
    data = r.json()
    if isinstance(data, dict):
        data = data.get('items') or data.get('catalog') or []
    out = []
    for it in data:
        txt = (it.get('name', '') + ' ' + it.get('category', ''))
        if terms and not any(t in txt for t in terms):
            continue
        if it.get('list_price', 0) > maxp:
            continue
        out.append({'sku': it['sku'], 'name': it['name'][:50], 'category': it.get('category'), 'list_price': it.get('list_price'), 'kind': it.get('kind'), 'shelf_hours': it.get('shelf_hours')})
    out.sort(key=lambda x: x['list_price'])
    return {'status': 200, 'total_catalog': len(data), 'matches': len(out), 'items': out[:limit]}
