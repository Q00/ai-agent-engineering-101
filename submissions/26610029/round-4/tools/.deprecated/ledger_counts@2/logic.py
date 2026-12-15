import time, httpx
from collections import Counter

def run(args, kit):
    hours = float(args.get('hours', 6))
    top = int(args.get('top', 25))
    max_pages = int(args.get('max_pages', 60))
    cutoff = time.time() - hours * 3600
    seq = 0
    scanned = 0
    recent = []
    with httpx.Client(timeout=30) as c:
        for _ in range(max_pages):
            r = c.get(kit.market + '/api/ledger', params={'after': seq})
            if r.status_code != 200:
                return {'status': r.status_code, 'text': r.text[:300]}
            page = r.json()
            if isinstance(page, dict):
                page = page.get('entries') or page.get('ledger') or []
            if not page:
                break
            scanned += len(page)
            for e in page:
                if e.get('ts', 0) >= cutoff and e.get('kind') not in ('join', 'round'):
                    recent.append(e)
            seq = page[-1].get('seq', seq)
    kinds = Counter(e.get('kind') for e in recent)
    names = Counter()
    cats = Counter()
    sealed = 0
    for e in recent:
        d = e.get('data') or {}
        if d.get('sealed') and not d.get('name') and not d.get('item'):
            sealed += 1
            continue
        nm = d.get('name') or d.get('item') or d.get('sku')
        if nm:
            names[str(nm)[:40]] += 1
        cat = d.get('category')
        if cat:
            cats[str(cat)] += 1
    return {'status': 200, 'last_seq': seq, 'scanned': scanned, 'recent': len(recent), 'kinds': dict(kinds), 'sealed': sealed, 'sample': recent[-3:], 'top_names': names.most_common(top), 'top_categories': cats.most_common(top)}
