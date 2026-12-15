import json, httpx

def run(args, kit):
    units = [str(u) for u in (args.get('units') or []) if u]
    start = int(args.get('start') or 0)
    count = min(int(args.get('count') or 50), 200)
    if kit.testing:
        return {'scanned': 0, 'matches': []}
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    matches, errors = [], 0
    with httpx.Client(timeout=20, headers=h) as c:
        for n in range(start, start + count):
            try:
                r = c.get(kit.market + '/api/ledger/sealed', params={'seq': n})
                if r.status_code != 200:
                    errors += 1
                    if errors > 5:
                        break
                    continue
                body = r.json()
            except Exception:
                errors += 1
                if errors > 5:
                    break
                continue
            txt = json.dumps(body, ensure_ascii=False)
            if any(u in txt for u in units):
                matches.append({'seq': n, 'entry': body})
    return {'scanned': count, 'errors': errors, 'matches': matches[:20]}
