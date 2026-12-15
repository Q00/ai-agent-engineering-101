import time, httpx
from collections import Counter, defaultdict

def run(args, kit):
    hours = float(args.get('hours', 6))
    top = int(args.get('top', 30))
    seq = int(args.get('start_after', 52000))
    max_pages = int(args.get('max_pages', 80))
    cutoff = time.time() - hours * 3600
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
            for e in page:
                if e.get('ts', 0) >= cutoff and e.get('kind') in ('settle', 'broken'):
                    recent.append(e)
            seq = page[-1].get('seq', seq)
    kinds = Counter(e.get('kind') for e in recent)
    names = Counter()
    amt = defaultdict(list)
    grades = defaultdict(Counter)
    sealed = 0
    for e in recent:
        d = e.get('data') or {}
        if e.get('kind') != 'settle':
            continue
        if d.get('sealed') and not d.get('name'):
            sealed += 1
            continue
        nm = str(d.get('name') or d.get('sku'))[:40]
        names[nm] += 1
        if d.get('amount') is not None:
            amt[nm].append(d['amount'])
        if d.get('grade'):
            grades[nm][d['grade']] += 1
    out = []
    for nm, n in names.most_common(top):
        a = amt.get(nm) or [0]
        out.append([nm, n, int(sum(a) / len(a)), dict(grades[nm])])
    return {'status': 200, 'last_seq': seq, 'recent': len(recent), 'kinds': dict(kinds), 'sealed': sealed, 'top_names': out}
