import httpx

def run(args, kit):
    max_pages = int(args.get('max_pages', 12) or 12)
    names = set(args.get('names') or [])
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
                d = e.get('data') or {}
                seq = int(e.get('seq') or 0)
                if e.get('kind') == 'settle':
                    nm = d.get('shop') or e.get('shop') or e.get('name')
                    if not nm or (names and nm not in names):
                        pass
                    else:
                        a = agg.setdefault(nm, {'settles': 0, 'volume': 0, 'first_seq': seq, 'last_seq': seq})
                        a['settles'] += 1
                        try:
                            a['volume'] += int(d.get('amount') or 0)
                        except Exception:
                            pass
                        a['last_seq'] = max(a['last_seq'], seq)
                after = max(after, seq)
            if len(entries) < 500:
                break
    except Exception as ex:
        return {'error': 'ledger: ' + str(ex), 'shops': agg, 'scanned': scanned}
    return {'shops': agg, 'scanned': scanned, 'after': after}
