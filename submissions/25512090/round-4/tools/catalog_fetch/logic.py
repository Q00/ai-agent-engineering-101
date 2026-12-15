import json
import httpx


def _esc(s):
    return (s or '').encode('ascii', 'backslashreplace').decode('ascii')


def run(args, kit):
    limit = max(1, min(int(args.get('limit', 20)), 200))
    sub = args.get('category_contains') or ''
    r = httpx.get(kit.market.rstrip('/') + '/api/catalog', timeout=20)
    r.raise_for_status()
    data = json.loads(r.content.decode('utf-8'))
    rows = data.get('rows', []) if isinstance(data, dict) else data
    if sub:
        rows = [x for x in rows if sub in (x.get('category') or '')]
    rows = sorted(rows, key=lambda x: x.get('list_price') or 0)
    out = []
    for x in rows[:limit]:
        out.append({
            'sku': x.get('sku'),
            'name_escaped': _esc(x.get('name')),
            'category_escaped': _esc(x.get('category')),
            'kind': x.get('kind'),
            'list_price': x.get('list_price'),
            'shelf_hours': x.get('shelf_hours'),
        })
    return {'count': len(rows), 'rows': out}
