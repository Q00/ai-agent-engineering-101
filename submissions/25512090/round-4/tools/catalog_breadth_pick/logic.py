import json

def _fetch_all(kit):
    import httpx
    rows = []
    offset = 0
    while True:
        r = httpx.get(kit.market + '/api/catalog', params={'limit': 200, 'offset': offset}, timeout=30)
        r.raise_for_status()
        data = r.json()
        batch = data if isinstance(data, list) else data.get('rows', [])
        if not batch:
            break
        rows.extend(batch)
        if len(batch) < 200 or offset > 5000:
            break
        offset += 200
    return rows

def run(args, kit):
    cats = [c for c in (args.get('categories') or []) if c]
    owned = set(args.get('owned_skus') or [])
    per = int(args.get('per_category') or 5)
    max_price = args.get('max_price')
    rows = _fetch_all(kit)
    picks = []
    for cat in cats:
        hits = []
        for r in rows:
            category = str(r.get('category', ''))
            if cat not in category or r.get('sku') in owned:
                continue
            price = r.get('list_price')
            if max_price is not None and price is not None and price > max_price:
                continue
            hits.append({'category': cat, 'sku': r.get('sku'), 'name': r.get('name'), 'list_price': price, 'shelf_hours': r.get('shelf_hours'), 'kind': r.get('kind')})
        hits.sort(key=lambda h: h['list_price'] if h['list_price'] is not None else 10**12)
        picks.extend(hits[:per])
    return json.dumps({'count': len(picks), 'picks': picks}, ensure_ascii=False)
