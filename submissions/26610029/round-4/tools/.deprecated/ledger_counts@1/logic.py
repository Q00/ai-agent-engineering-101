import time, json
import httpx
from collections import Counter

def run(args, kit):
    after = int(args.get('after') or (int(time.time()) - 6*3600))
    top = int(args.get('top') or 25)
    r = httpx.get(kit.market.rstrip('/') + '/api/ledger', params={'after': after}, timeout=40)
    try:
        data = r.json()
    except Exception:
        return {'status': r.status_code, 'text': r.text[:1500]}
    if isinstance(data, dict):
        entries = data.get('entries') or data.get('ledger') or data.get('items') or data.get('sales') or []
    else:
        entries = data
    if not isinstance(entries, list):
        return {'status': r.status_code, 'keys': list(data.keys())[:20] if isinstance(data, dict) else None, 'text': r.text[:1500]}
    names = Counter(); cats = Counter(); skipped = 0
    for e in entries:
        if not isinstance(e, dict):
            continue
        n = e.get('name') or e.get('item') or e.get('title')
        c = e.get('category') or e.get('cat')
        if not n or n == 'sealed':
            skipped += 1
            continue
        names[str(n)[:40]] += 1
        if c:
            cats[str(c)[:40]] += 1
    return {'status': r.status_code, 'total': len(entries), 'skipped_nameless': skipped, 'sample': entries[:2], 'top_names': names.most_common(top), 'top_categories': cats.most_common(top)}
