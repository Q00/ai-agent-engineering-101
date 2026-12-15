import httpx

CANDS = ['cheapest-in-town','온종일마트','SUNGJINHO','nocha12','정직한 Daintlab마트','로얄 서클(Royal Circle)','dariaklt','outseop','soonyshop','yms979','seochanit']

def _rows(body):
    if isinstance(body, list):
        return body
    for k in ('entries','rows','ledger','items'):
        if isinstance(body.get(k), list):
            return body[k]
    return []

def _fetch(kit, max_pages):
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    out, after = [], 0
    for _ in range(max_pages):
        r = httpx.get(kit.market + '/api/ledger', params={'after': after}, headers=h, timeout=30)
        r.raise_for_status()
        rows = _rows(r.json())
        if not rows:
            break
        out.extend(rows)
        after = rows[-1].get('seq', after)
        if len(rows) < 500:
            break
    return out

def run(args, kit):
    names = args.get('names') or CANDS
    if args.get('fixture') is not None:
        entries = args['fixture']
    else:
        entries = _fetch(kit, int(args.get('max_pages', 40)))
    entries = sorted(entries, key=lambda e: e.get('seq', 0))
    urls = {n: set() for n in names}
    for e in entries:
        d = e.get('data') or {}
        if e.get('kind') == 'join' and d.get('role') == 'shop' and d.get('name') in urls and d.get('url'):
            urls[d['name']].add(d['url'])
    owner_of = {}
    for n, s in urls.items():
        for u in s:
            owner_of.setdefault(u, set()).add(n)
    res = {n: {'settles': 0, 'volume': 0, 'url_settles': 0, 'url_volume': 0, 'first_seq': None, 'last_seq': None} for n in names}
    last = {}
    for e in entries:
        d = e.get('data') or {}
        seq = e.get('seq')
        if e.get('kind') == 'join' and d.get('role') == 'shop':
            if d.get('url'):
                last[d['url']] = d.get('name')
        elif e.get('kind') == 'settle':
            shop = d.get('shop')
            amt = int(d.get('amount', 0) or 0)
            for n in owner_of.get(shop, ()):
                res[n]['url_settles'] += 1
                res[n]['url_volume'] += amt
            o = last.get(shop)
            if o in res:
                r = res[o]
                r['settles'] += 1
                r['volume'] += amt
                r['first_seq'] = r['first_seq'] or seq
                r['last_seq'] = seq
    for n in names:
        res[n]['urls'] = sorted(urls[n])
    return {'scanned': len(entries), 'candidates': res}
