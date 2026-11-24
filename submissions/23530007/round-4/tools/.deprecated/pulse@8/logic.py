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
    ex = lambda u: u.get('expires_at') if isinstance(u.get('expires_at'), (int, float)) else 9e18
    scost = sum(int(u.get('cost') or 0) for u in us)
    stock = {}
    for u in us:
        stock[u['sku']] = stock.get(u['sku'], 0) + 1
    res = {'balance': inv.get('balance'), 'units': len(us), 'skus': len(stock), 'stock_cost': scost,
           'exp24h': sum(1 for u in us if ex(u) < now + 86400), 'restock': inv.get('restock'), 'now': now}
    cat = {}
    try:
        for c in httpx.get(kit.market + '/api/catalog', timeout=20).json():
            cat[c['sku']] = c
    except Exception:
        pass
    ocost = {o.get('unit'): int(o.get('cost') or 0) for o in rd('state/offers.jsonl') if o.get('unit')}
    rows = []
    try:
        rows = httpx.get(kit.market + '/api/ledger?after=-500', headers=h, timeout=20).json()
    except Exception:
        pass
    n1 = rev1 = cost1 = sold6 = 0; s3 = {}; other = {}; market = {}; soldu = set()
    for r in rows if isinstance(rows, list) else []:
        if r.get('kind') != 'settle':
            continue
        d = r.get('data') or {}; sku = d.get('sku'); ts = r.get('ts') or 0
        if d.get('unit') in ocost or (kit.shop_url and kit.shop_url in str(d.get('shop', ''))):
            soldu.add(d.get('unit'))
            if ts >= now - 10800:
                s3[sku] = s3.get(sku, 0) + 1
            if ts >= now - 21600:
                sold6 += ocost.get(d.get('unit'), 0)
            if ts >= now - 3600:
                n1 += 1; rev1 += int(d.get('amount') or 0); cost1 += ocost.get(d.get('unit'), 0)
        else:
            other[sku] = other.get(sku, 0) + 1; market[sku] = int(d.get('amount') or 0)
    seen = {}
    try:
        seen = json.load(open('state/seen.json'))
    except Exception:
        pass
    for u in us:
        if u.get('kind') not in ('goods', 'good'):
            seen[u['unit']] = [int(u.get('cost') or 0), ex(u)]
    invu = {u['unit'] for u in us}; waste = 0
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
    mult = float(P('stock.multiplier_on_brake', 1.5)) if brake else float(P('stock.multiplier', 2.5))
    cap = int(P('stock.ceiling', 1500000)); reserve = int(P('stock.wallet_reserve', 1500000))
    target = int(max(int(P('stock.floor', 200000)), min(cap, mult * cost1)))
    res.update({'sold_1h': n1, 'rev_1h': rev1, 'cost_1h': cost1, 'sold_3h': sum(s3.values()), 'target': target,
                'cap': cap, 'brake': brake, 'waste6h': waste, 'sold_cost6h': sold6})
    cnt = {}
    for q in rd('state/requests.jsonl'):
        if (q.get('t') or 0) < now - 10800:
            continue
        codes = set(re.findall(r'G[0-9a-f]{8}', str(q.get('text', ''))))
        if isinstance(q.get('skus'), list):
            codes |= {str(x) for x in q['skus']}
        for c in codes:
            cnt[c] = cnt.get(c, 0) + 1
    maxlp = int(P('plan.max_list_price', 300000)); goods = bool(P('plan.goods', False))
    mg = int(P('plan.min_lot_gain', 800)); qmax = int(P('plan.qty_top', 4))
    def ok(s, q):
        c = cat.get(s)
        if not c or (c.get('list_price') or 0) > maxlp:
            return False
        if not goods and c.get('kind') in ('goods', 'good'):
            return False
        lp = int(c.get('list_price') or 0); p = int(lp * 0.75)
        return (p - p // 100 - 210 - lp * 0.5) * q >= mg
    plan = []; sn = set()
    for s in sorted(s3, key=lambda s: -s3[s])[:10]:
        hold = min(qmax, -(-s3[s] // 2))
        if stock.get(s, 0) < s3[s] / 2 and ok(s, hold - stock.get(s, 0)):
            plan.append({'sku': s, 'qty': hold, 'why': 'top3h'}); sn.add(s)
    for s in sorted(cnt, key=lambda s: -cnt[s]):
        if s not in sn and stock.get(s, 0) == 0 and ok(s, 1):
            plan.append({'sku': s, 'qty': 1, 'why': 'unserved'}); sn.add(s)
    plan = plan[:int(P('plan.max_rows', 30))]
    if not kit.testing:
        wr('state/plan.json', [{'sku': x['sku'], 'qty': x['qty']} for x in plan])
        wr('state/cap.json', {'target': target, 'cap': cap, 'reserve': reserve, 'brake': brake, 'stock_cost': scost, 't': now})
        wr('state/seen.json', seen)
        wr('state/market.json', {})
    res['unserved_top5'] = sorted(cnt.items(), key=lambda x: -x[1])[:5]
    res['market_sales'] = sorted(other.items(), key=lambda x: -x[1])[:6]
    res['top3h'] = sorted(s3.items(), key=lambda x: -x[1])[:10]
    res['plan'] = [x['sku'] + ':' + str(x['qty']) + ':' + x['why'] for x in plan]
    out = json.dumps(res, ensure_ascii=False)
    return res if len(out) < 2000 else {k: res[k] for k in res if k not in ('market_sales', 'top3h')}
