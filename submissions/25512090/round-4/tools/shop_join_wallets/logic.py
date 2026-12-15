import httpx

def run(args, kit):
    max_pages = int(args.get('max_pages', 12) or 12)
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
                if e.get('kind') == 'join' and d.get('role') == 'shop':
                    nm = e.get('name') or d.get('name')
                    pk = d.get('pubkey')
                    a = agg.setdefault(nm, {'pubkeys': [], 'joins': 0, 'first_seq': seq, 'last_seq': seq})
                    a['joins'] += 1
                    a['last_seq'] = max(a['last_seq'], seq)
                    if pk and pk not in a['pubkeys']:
                        a['pubkeys'].append(pk)
                after = max(after, seq)
            if len(entries) < 500:
                break
    except Exception as ex:
        return {'error': 'ledger: ' + str(ex), 'shops': agg, 'scanned': scanned}
    return {'shops': agg, 'scanned': scanned, 'after': after}
