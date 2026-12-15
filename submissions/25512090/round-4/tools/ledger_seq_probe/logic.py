import json, httpx
def run(args, kit):
    units = [str(u) for u in (args.get('units') or []) if u]
    after = int(args.get('after') or 0)
    if kit.testing:
        return {'scanned': 0, 'matches': []}
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    with httpx.Client(timeout=30, headers=h) as c:
        r = c.get(kit.market + '/api/ledger', params={'after': after})
    if r.status_code != 200:
        return {'error': 'status %d' % r.status_code, 'body': r.text[:200]}
    body = r.json()
    rows = body.get('entries', []) if isinstance(body, dict) else body
    matches = []
    for e in rows:
        txt = json.dumps(e, ensure_ascii=False)
        if any(u in txt for u in units):
            matches.append(e)
    seqs = [e.get('seq') for e in rows if isinstance(e, dict) and e.get('seq') is not None]
    return {'after': after, 'scanned': len(rows), 'seq_range': [min(seqs), max(seqs)] if seqs else None, 'matches': matches[:20]}
