import json

def run(args, kit):
    import httpx
    after = 5400
    lines_total = 0
    hits = []
    pages = 0
    while pages < 200:
        r = httpx.get(kit.market + '/api/ledger', params={'after': after}, timeout=20)
        r.raise_for_status()
        rows = r.json()
        if isinstance(rows, dict):
            rows = rows.get('lines') or rows.get('items') or []
        pages += 1
        if not rows:
            break
        for row in rows:
            s = json.dumps(row, ensure_ascii=False)
            lines_total += 1
            if 'o-e210b2598745' in s or '0xd4d00d10' in s:
                hits.append({'seq': row.get('seq'), 'snippet': s[:300]})
        last = rows[-1].get('seq')
        if len(rows) < 500 or last is None:
            break
        after = last
    return {'lines_read': lines_total, 'pages': pages, 'hits': hits}
