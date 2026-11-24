import httpx, time, json, re, os
def P(path, d):
    try:
        v = json.load(open('ops/params.json', encoding='utf-8'))
        for k in path.split('.'):
            v = v[k]
        return v if isinstance(v, type(d)) or (isinstance(d, float) and isinstance(v, int)) else d
    except Exception:
        return d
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
    scost = sum(int(u.get('cost') or 0) for u in us)
    res = {'balance': inv.get('balance'), 'units': len(us), 'skus': len({u['sku'] for u in us}),
           'stock_cost': scost, 'exp24h': sum(1 for u in us if ex(u) < now + 86400),
           'restock': inv.get('restock'), 'now': now}
    have = {u['sku'] for u in us}
    cat = {}
    try:
        for c in httpx.get(kit.market + '/api/catalog', timeout=20).json():
            cat[c['sku']] = c
    except Exception:
        pass
    offers = rd('state/offers.jsonl')
    ocost = {o.get('unit'): int(o.get('cost') or 0) for o in offers if o.get('unit')}
    rows = []
    try:
        rows = httpx.get(kit.market + '/api/ledger?after=-500', headers=h, timeout=20).json()
    except Exception:
        pass
    mine_n = 0; mine_rev = 0; mine_cost = 0; mine_sku = {}; other_sku = {}; market = {}; sold6 = 0; soldu = set()
    for r in rows if isinstance(rows, list) else []:
        if r.get('kind') != 'settle':
            continue
        d = r.get('data') or {}
        sku = d.get('sku')
        ours = d.get('unit') in ocost or (kit.shop_url and kit.shop_url in str(d.get('shop', '')))
        ts = r.get('ts') or 0
        if ours:
            soldu.add(d.get('unit'))
            if ts >= now - 10800:
                mine_sku[sku] = mine_sku.get(sku, 0) + 1
            if ts >= now - 21600:
                sold6 += ocost.get(d.get('unit'), 0)
            if ts >= now - 3600:
                mine_n += 1; mine_rev += int(d.get('amount') or 0)
                mine_cost += ocost.get(d.get('unit'), 0)
        else:
            other_sku[sku] = other_sku.get(sku, 0) + 1
            market[sku] = int(d.get('amount') or 0)
    seen = {}
    try:
        seen = json.load(open('state/seen.json'))
    except Exception:
        pass
    for u in us:
        if u.get('kind') not in ('goods', 'good'):
            seen[u['unit']] = [int(u.get('cost') or 0), ex(u)]
    invu = {u['unit'] for u in us}
    waste = 0
    for k, v in list(seen.items()):
        if v[1] < now - 86400:
            del seen[k]; continue
        if k not in invu and k not in soldu and now - 21600 <= v[1] < now:
            waste += v[0]
    prev = {}
    try:
        prev = json.load(open('state/cap.json'))
    except Exception:
        pass
    brake = bool(prev.get('brake'))
    ratio = waste / sold6 if sold6 else (1.0 if waste else 0.0)
    if ratio > float(P('stock.brake_on', 0.05)):
        brake = True
    elif ratio < float(P('stock.brake_off', 0.02)):
        brake = False
    mult = float(P('stock.multiplier_on_brake', 2.0)) if brake else float(P('stock.multiplier', 3.0))
    cap = int(P('stock.ceiling', 1500000))
    reserve = int(P('stock.wallet_reserve', 1500000))
    target = int(max(int(P('stock.floor', 200000)), min(cap, mult * mine_cost)))
    res.update({'sold_1h': mine_n, 'rev_1h': mine_rev, 'cost_1h': mine_cost, 'target': target, 'cap': cap,
                'brake': brake, 'waste6h': waste, 'sold_cost6h': sold6})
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
    maxlp = int(P('plan.max_list_price', 300000))
    allow_goods = bool(P('plan.goods', False))
    def ok(s):
        c = cat.get(s)
        if not c:
            return False
        if (c.get('list_price') or 0) > maxlp:
            return False
        return allow_goods or c.get('kind') not in ('goods', 'good')
    pr = int(P('plan.popular_requests_3h', 3)); ps = int(P('plan.popular_sales_3h', 2)); ts_ = int(P('plan.top_sales_3h', 4))
    qd = int(P('plan.qty_default', 2)); qp = int(P('plan.qty_popular', 3)); qt = int(P('plan.qty_top', 4))
    def hot(s):
        return cnt.get(s, 0) >= pr or mine_sku.get(s, 0) >= ps
    base = [s for s, _ in sorted(cnt.items(), key=lambda x: -x[1])] + sorted(mine_sku, key=lambda s: -mine_sku[s]) + sorted(other_sku, key=lambda s: -other_sku[s])
    order = [s for s in base if hot(s)] + [s for s in base if not hot(s)]
    plan = []; sn = set(); dropped = 0
    for s in order:
        if s in sn or not ok(s):
            continue
        sn.add(s)
        n = mine_sku.get(s, 0)
        q = qt if n >= ts_ else (qp if hot(s) else qd)
        nm = str(cat[s].get('name', ''))
        if '쌀' in nm and '5kg' in nm:
            q = max(q, qt)
        lp = int(cat[s].get('list_price') or 0)
        gain = (lp * 0.75 - lp * 0.75 // 100 - 210 - lp * 0.55) * q
        if gain < float(P('plan.min_lot_gain', 800)):
            dropped += 1
            continue
        plan.append({'sku': s, 'qty': q})
        if len(plan) >= int(P('plan.max_lines', 30)):
            break
    res['unserved_top5'] = [s for s, _ in sorted(cnt.items(), key=lambda x: -x[1]) if s not in have][:5]
    res['plan_lines'] = len(plan)
    res['dropped_low_gain'] = dropped
    res['market_sales'] = dict(list(market.items())[:10])
    if not kit.testing:
        if plan:
            wr('state/plan.json', plan)
        wr('state/cap.json', {'target': target, 'cap': cap, 'brake': brake, 'reserve': reserve})
        wr('state/seen.json', seen)
        wr('state/market.json', {})
    return res