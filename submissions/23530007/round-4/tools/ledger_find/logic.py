import httpx, json

def run(args, kit):
    q = args.get('q') or []
    if isinstance(q, str):
        q = [q]
    pages = int(args.get('pages', 6))
    n = int(args.get('n', 5))
    kind = args.get('kind')
    out = []
    first = None
    with httpx.Client(timeout=20) as c:
        rows = c.get(kit.market + '/api/ledger', params={'after': -500}).json()
        p = 0
        while True:
            if not rows:
                break
            if first is None:
                first = rows[-1].get('seq')
            for r in reversed(rows):
                if kind and r.get('kind') != kind:
                    continue
                s = json.dumps(r, ensure_ascii=False)
                if any(x in s for x in q):
                    out.append(s[:1500])
                    if len(out) >= n:
                        return {'matches': out, 'newest_seq': first}
            p += 1
            lo = rows[0].get('seq', 0)
            if p >= pages or lo <= 1:
                break
            rows = c.get(kit.market + '/api/ledger', params={'after': max(0, lo - 501)}).json()
            rows = [r for r in rows if r.get('seq', 0) < lo]
    return {'matches': out, 'newest_seq': first, 'pages': p}
