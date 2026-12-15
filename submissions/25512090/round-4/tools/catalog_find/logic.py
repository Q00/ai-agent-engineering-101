import json
import httpx

def run(args, kit):
    needle = args.get('name_contains', '주스')
    cat = args.get('category_contains', '')
    want = int(args.get('want', 30))
    seen = {}
    with httpx.Client(timeout=20) as c:
        for off in range(0, 2000, 200):
            r = c.get(kit.market + '/api/catalog', params={'limit': 200, 'offset': off, 'category_contains': cat})
            if r.status_code != 200:
                break
            d = r.json()
            rows = d.get('rows', d) if isinstance(d, dict) else d
            new = 0
            for row in rows:
                if row['sku'] not in seen:
                    seen[row['sku']] = row
                    new += 1
            if new == 0:
                break
    hits = []
    for row in seen.values():
        nm = row.get('name') or row.get('name_escaped') or ''
        cg = row.get('category') or row.get('category_escaped') or ''
        if needle in nm and '생수' not in cg:
            hits.append({'sku': row['sku'], 'name': nm.encode('ascii', 'backslashreplace').decode(), 'category': cg.encode('ascii', 'backslashreplace').decode(), 'list_price': row.get('list_price'), 'shelf_hours': row.get('shelf_hours'), 'kind': row.get('kind')})
    hits.sort(key=lambda h: h['list_price'] or 0)
    return {'count': len(hits), 'hits': hits[:want]}
