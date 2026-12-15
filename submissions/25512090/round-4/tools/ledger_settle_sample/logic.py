import httpx

def run(args, kit):
    want = int(args.get('want', 3) or 3)
    max_pages = int(args.get('max_pages', 2) or 2)
    base = kit.market.rstrip('/')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    samples = []
    keys = set()
    data_keys = set()
    after = 0
    scanned = 0
    try:
        for _ in range(max_pages):
            r = httpx.get(base + '/api/ledger', params={'after': after}, headers=headers, timeout=30)
            if r.status_code != 200:
                return {'error': 'ledger status ' + str(r.status_code), 'settle_samples': samples, 'scanned': scanned}
            body = r.json()
            entries = body.get('entries', body) if isinstance(body, dict) else body
            if not entries:
                break
            for e in entries:
                scanned += 1
                seq = int(e.get('seq') or 0)
                if e.get('kind') == 'settle':
                    keys.update(e.keys())
                    d = e.get('data') or {}
                    data_keys.update(d.keys())
                    if len(samples) < want:
                        samples.append(e)
                after = max(after, seq)
            if len(entries) < 500:
                break
    except Exception as ex:
        return {'error': 'ledger: ' + str(ex), 'settle_samples': samples, 'scanned': scanned}
    return {'settle_samples': samples, 'keys': sorted(keys), 'data_keys': sorted(data_keys), 'scanned': scanned}
