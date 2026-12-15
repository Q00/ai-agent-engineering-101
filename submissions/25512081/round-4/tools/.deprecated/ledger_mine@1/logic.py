import httpx

def run(args, kit):
    limit = int(args.get('limit') or 20)
    kind = args.get('kind')
    try:
        r = httpx.get(kit.market + '/api/ledger', timeout=50)
        led = r.json()
    except Exception as e:
        return {'error': str(e)[:200]}
    if not isinstance(led, list):
        return {'error': 'unexpected ledger', 'sample': str(led)[:300]}
    def shop_of(e):
        d = e.get('data') or {}
        return d.get('shop') or d.get('name')
    mine = [e for e in led if shop_of(e) == kit.name and e.get('kind') not in ('join',)]
    if kind:
        mine = [e for e in mine if e.get('kind') == kind]
    out = {'total': len(led), 'last_seq': led[-1].get('seq') if led else None, 'kinds': {}, 'mine': mine[-limit:]}
    for e in led:
        k = e.get('kind')
        out['kinds'][k] = out['kinds'].get(k, 0) + 1
    if args.get('all_shops'):
        s = [e for e in led if e.get('kind') == 'settle'][-200:]
        by = {}
        for e in s:
            d = e.get('data') or {}
            sku = d.get('sku') or d.get('item')
            if not sku:
                continue
            b = by.setdefault(sku, {'n': 0, 'prices': []})
            b['n'] += 1
            b['prices'].append(d.get('price') or d.get('amount'))
        out['sales_by_sku'] = by
    return out
