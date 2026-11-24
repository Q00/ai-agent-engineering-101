import httpx, time, json, re, os
def rd(p):
    out = []
    try:
        for l in open(p):
            try:
                out.append(json.loads(l))
            except Exception:
                pass
    except Exception:
        pass
    return out
def wr(p, o):
    os.makedirs('state', exist_ok=True)
    t = p + '.tmp'
    json.dump(o, open(t, 'w'), ensure_ascii=False)
    os.replace(t, p)
def run(args, kit):
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    inv = httpx.get(kit.market + '/api/inventory', headers=h, timeout=15).json()
    now = int(time.time())
    us = inv.get('units', [])
    def ex(u):
        e = u.get('expires_at')
        return e if isinstance(e, (int, float)) else 9e18
    res = {'balance': inv.get('balance'), 'units': len(us), 'skus': len({u['sku'] for u in us}),
           'stock_cost': sum(int(u.get('cost') or 0) for u in us),
           'exp24h': sum(1 for u in us if ex(u) < now + 86400), 'restock': inv.get('restock'), 'now': now}
    have = {}
    for u in us:
        have[u['sku']] = have.get(u['sku'], 0) + 1
    cat = {}
    try:
        for c in httpx.get(kit.market + '/api/catalog', timeout=20).json():
            cat[c['sku']] = c
    except Exception:
        pass
    offers = rd('state/offers.jsonl')
    offered = {o.get('unit') for o in offers if o.get('unit')}
    rows = []
    try:
        rows = httpx.get(kit.market + '/api/ledger?after=-500', headers=h, timeout=20).json()
    except Exception:
        pass
    mine_n = 0; mine_rev = 0; mine_sku = {}; other_sku = {}; market = {}
    for r in rows if isinstance(rows, list) else []:
        if r.get('kind') != 'settle':
            continue
        d = r.get('data') or {}
        sku = d.get('sku')
        ours = d.get('unit') in offered or (kit.shop_url and kit.shop_url in str(d.get('shop', '')))
        if ours:
            mine_sku[sku] = mine_sku.get(sku, 0) + 1
            if (r.get('ts') or 0) >= now - 3600:
                mine_n += 1; mine_rev += int(d.get('amount') or 0)
        else:
            other_sku[sku] = other_sku.get(sku, 0) + 1
            market[sku] = int(d.get('amount') or 0)
    res['sold_1h'] = mine_n; res['rev_1h'] = mine_rev
    cnt = {}
    for q in rd('state/requests.jsonl'):
        t = q.get('t') or 0
        if t < now - 10800:
            continue
        codes = set(re.findall(r'G[0-9a-f]{8}', str(q.get('text', ''))))
        sk = q.get('skus')
        if isinstance(sk, list):
            codes |= {str(x) for x in sk}
        for c in codes:
            cnt[c] = cnt.get(c, 0) + 1
    def ok(s):
        c = cat.get(s)
        if not c:
            return False
        lp = c.get('list_price') or 0
        return lp <= 300000 and c.get('kind') not in ('goods', 'good')
    order = [s for s, _ in sorted(cnt.items(), key=lambda x: -x[1])] + sorted(mine_sku, key=lambda s: -mine_sku[s]) + sorted(other_sku, key=lambda s: -other_sku[s])
    plan = []; seen = set()
    for s in order:
        if s in seen or not ok(s):
            continue
        seen.add(s)
        lp = cat[s]['list_price']
        q = 1 if lp > 30000 else (3 if cnt.get(s, 0) >= 3 else 2)
        plan.append({'sku': s, 'qty': q})
        if len(plan) >= 30:
            break
    res['unserved_top5'] = [s for s, _ in sorted(cnt.items(), key=lambda x: -x[1]) if s not in have][:5]
    res['plan_lines'] = len(plan)
    res['market_sales'] = dict(list(market.items())[:12])
    if not kit.testing:
        if plan:
            wr('state/plan.json', plan)
        wr('state/market.json', {})
    return res