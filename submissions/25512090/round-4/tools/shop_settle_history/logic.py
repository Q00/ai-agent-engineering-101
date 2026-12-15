import httpx

def run(args, kit):
    max_pages = int(args.get('max_pages', 12) or 12)
    names = [str(n).lower() for n in (args.get('names') or []) if n]
    base = kit.market.rstrip('/')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    agg = {}
    after = 0
    scanned = 0
    try:
        for _ in range(max_pages):
            r = httpx.get(base + '/api/ledger', params={'after': after}, headers=headers, timeout=30)
            if r.status_code != 200:
                return {'error': 'ledger status ' + str(r.status_code), 'shops': agg, 'scanned': scanned}
            body = r.json()
            entries = body.get('entries', body) if isinstance(body, dict) else body
            if not entries:
                break
            for e in entries:
                scanned += 1
                seq = int(e.get('seq') or 0)
                if e.get('kind') == 'settle':
                    d = e.get('data') or {}
                    url = str(d.get('shop') or '')
                    if url and (not names or any(n in url.lower() for n in names)):
                        a = agg.setdefault(url, {'settles': 0, 'volume': 0, 'first_seq': seq, 'last_seq': seq})
                        a['settles'] += 1
                        try:
                            a['volume'] += int(d.get('amount') or 0)
                        except Exception:
                            pass
                        a['first_seq'] = min(a['first_seq'], seq)
                        a['last_seq'] = max(a['last_seq'], seq)
                after = max(after, seq)
            if len(entries) < 500:
                break
    except Exception as ex:
        return {'error': 'ledger: ' + str(ex), 'shops': agg, 'scanned': scanned}
    return {'shops': agg, 'scanned': scanned, 'after': after}
