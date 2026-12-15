import httpx

def run(args, kit):
    limit = int(args.get('limit', 20))
    kind = args.get('kind')
    after = int(args.get('after', 0))
    name = kit.name
    me = kit.address('shop').lower() if hasattr(kit, 'address') else ''
    rows = []
    last = after
    with httpx.Client(timeout=30) as c:
        for _ in range(200):
            r = c.get(kit.market + '/api/ledger', params={'after': last})
            if r.status_code != 200:
                return {'error': r.status_code, 'text': r.text[:200], 'last_seq': last}
            page = r.json()
            if not page:
                break
            rows.extend(page)
            nl = page[-1]['seq']
            if nl <= last:
                break
            last = nl
    def is_mine(e):
        d = e.get('data') or {}
        for k in ('shop', 'name'):
            if d.get(k) == name:
                return True
        return me and me in str(d).lower()
    kinds = {}
    for e in rows:
        kinds[e['kind']] = kinds.get(e['kind'], 0) + 1
    mine = [e for e in rows if is_mine(e) and (not kind or e['kind'] == kind)]
    out = {'total': len(rows), 'last_seq': last, 'kinds': kinds, 'mine': mine[-limit:]}
    if args.get('all_shops'):
        s = {}
        for e in [e for e in rows if e['kind'] == 'settle'][-200:]:
            d = e.get('data') or {}
            k = d.get('sku') or d.get('item') or '?'
            s[k] = s.get(k, 0) + 1
        out['sales_by_sku'] = s
    return out
