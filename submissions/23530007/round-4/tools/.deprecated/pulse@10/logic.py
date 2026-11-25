import httpx, time, json, re, os
def P(path, d):
    try:
        v = json.load(open('ops/params.json', encoding='utf-8'))
        for k in path.split('.'): v = v[k]
        return v if isinstance(v, type(d)) or (isinstance(d, float) and isinstance(v, int)) else d
    except Exception: return d
def rd(p):
    out = []
    try:
        for l in open(p):
            try: out.append(json.loads(l))
            except Exception: pass
    except Exception: pass
    return out
def wr(p, o):
    os.makedirs('state', exist_ok=True); t = p + '.tmp'
    json.dump(o, open(t, 'w'), ensure_ascii=False); os.replace(t, p)
BADC = ('즉석', '육류', '정육', '축산', '돈육', '우육', '계육')
MEAT = ('고기', '돼지', '한우', '삼겹', '목살', '갈비', '닭', '오리', '등심', '안심', '불고기', '차돌', '육우')
def bad(c):
    k = str(c.get('category', '')); nm = str(c.get('name', ''))
    return any(b in k for b in BADC) or ('고기' in k and any(m in nm for m in MEAT))
def run(args, kit):
    M = kit.market; h = {'authorization': 'Bearer ' + kit.token('shop')}
    inv = httpx.get(M + '/api/inventory', headers=h, timeout=15).json()
    now = int(time.time()); us = inv.get('units', [])
    ex = lambda u: u.get('expires_at') if isinstance(u.get('expires_at'), (int, float)) else 9e18
    scost = sum(int(u.get('cost') or 0) for u in us); stock = {}
    for u in us: stock[u['sku']] = stock.get(u['sku'], 0) + 1
    res = {'balance': inv.get('balance'), 'units': len(us), 'skus': len(stock), 'stock_cost': scost,
           'exp24h': sum(1 for u in us if ex(u) < now + 86400), 'restock': inv.get('restock')}
    cat = {}
    try:
        for c in httpx.get(M + '/api/catalog', timeout=20).json(): cat[c['sku']] = c
    except Exception: pass
    ocost = {o.get('unit'): int(o.get('cost') or 0) for o in rd('state/offers.jsonl') if o.get('unit')}
    rows = []
    try: rows = httpx.get(M + '/api/ledger?after=-500', headers=h, timeout=20).json()
    except Exception: pass
    n1 = rev1 = cost1 = sold6 = 0; s3 = {}; soldu = set(); rat = {}; msold = {}; csold = {}
    for r in rows if isinstance(rows, list) else []:
        if r.get('kind') != 'settle': continue
        d = r.get('data') or {}; sku = d.get('sku'); ts = r.get('ts') or 0; c = cat.get(sku) or {}
        lp = int(c.get('list_price') or 0); amt = int(d.get('amount') or 0)
        if ts >= now - 10800 and lp:
            rat.setdefault(sku, []).append(amt / lp); msold[sku] = msold.get(sku, 0) + 1
            k = c.get('category', '?'); csold[k] = csold.get(k, 0) + 1
        if d.get('unit') in ocost or (kit.shop_url and kit.shop_url in str(d.get('shop', ''))):
            soldu.add(d.get('unit')); oc = ocost.get(d.get('unit'), 0)
            if ts >= now - 10800: s3[sku] = s3.get(sku, 0) + 1
            if ts >= now - 21600: sold6 += oc
            if ts >= now - 3600: n1 += 1; rev1 += amt; cost1 += oc
    seen = {}
    try: seen = json.load(open('state/seen.json'))
    except Exception: pass
    for u in us:
        if u.get('kind') not in ('goods', 'good'): seen[u['unit']] = [int(u.get('cost') or 0), ex(u)]
    invu = {u['unit'] for u in us}; waste = 0
    for k, v in list(seen.items()):
        if v[1] < now - 86400: del seen[k]; continue
        if k not in invu and k not in soldu and now - 21600 <= v[1] < now: waste += v[0]
    prev = {}
    try: prev = json.load(open('state/cap.json'))
    except Exception: pass
    brake = bool(prev.get('brake')); ratio = waste / sold6 if sold6 else (1.0 if waste else 0.0)
    if ratio > float(P('stock.brake_on', 0.05)): brake = True
    elif ratio < float(P('stock.brake_off', 0.02)): brake = False
    mult = float(P('stock.multiplier_on_brake', 1.5)) if brake else float(P('stock.multiplier', 2.5))
    cap = int(P('stock.ceiling', 1500000))
    tmin = max(int(P('stock.floor', 200000)), int(P('stock.target_min', 450000)))
    target = int(min(cap, max(tmin, mult * cost1)))
    top = 0; tops = ''
    try:
        for s in httpx.get(M + '/api/shops', timeout=15).json().get('shops', []):
            n = sum(int(x or 0) for x in (s.get('stock') or {}).values())
            if s.get('name') != kit.name and n > top: top = n; tops = s.get('name')
    except Exception: pass
    tcount = int(min(int(P('shelf.max', 400)), max(int(P('shelf.min', 100)), float(P('shelf.ratio', 0.8)) * top)))
    maxuc = int(P('shelf.max_unit_cost', 4000)); sq = int(P('shelf.qty', 4))
    miss = max(0, tcount - len(us))
    target = int(min(cap, max(target, scost + miss * maxuc * 0.7)))
    cnt = {}
    for q in rd('state/requests.jsonl'):
        if (q.get('t') or 0) < now - 10800: continue
        codes = set(re.findall(r'G[0-9a-f]{8}', str(q.get('text', ''))))
        if isinstance(q.get('skus'), list): codes |= {str(x) for x in q['skus']}
        for c in codes: cnt[c] = cnt.get(c, 0) + 1
    maxlp = int(P('plan.max_list_price', 300000)); goods = bool(P('plan.goods', False))
    mg = int(P('plan.min_lot_gain', 800)); qmax = int(P('plan.qty_top', 4)); rmin = float(P('plan.min_ratio', 0.55))
    avg = lambda l: sum(l) / len(l) if l else 1.0
    def ok(s, q):
        c = cat.get(s)
        if not c or q < 1 or (c.get('list_price') or 0) > maxlp or bad(c): return False
        if not goods and c.get('kind') in ('goods', 'good'): return False
        if s in rat and avg(rat[s]) < rmin: return False
        lp = int(c.get('list_price') or 0); p = int(lp * 0.72)
        return (p - p // 100 - 210 - lp * 0.5) * q >= mg
    plan = {}
    def add(s, q, why):
        if s in plan or not ok(s, q): return 0
        plan[s] = [q, why]; return max(0, q - stock.get(s, 0))
    for s, n in sorted(s3.items(), key=lambda x: -x[1]): add(s, min(qmax, max(1, -(-n // 3) + 1)), 'sold3h:%d' % n)
    for s, n in sorted(cnt.items(), key=lambda x: -x[1]): add(s, 3 if n >= 3 else 2, 'asked:%d' % n)
    def cheap(c):
        lp = int(c.get('list_price') or 0)
        return c.get('kind') not in ('goods', 'good') and lp >= 3000 and lp * 0.5 < maxuc
    fill = 0
    for s, n in sorted(msold.items(), key=lambda x: -x[1]):
        if fill >= miss: break
        if cat.get(s) and cheap(cat[s]): fill += add(s, sq, 'shelf:mkt%d' % n)
    cs = [c for c in cat.values() if cheap(c) and int(c.get('shelf_hours') or 0) >= 96 and csold.get(c.get('category'), 0)]
    cs.sort(key=lambda c: (-csold.get(c.get('category'), 0), int(c.get('list_price') or 0)))
    usedc = {}
    for c in cs:
        if fill >= miss: break
        k = c.get('category')
        if usedc.get(k, 0) >= 3: continue
        g = add(c['sku'], sq, 'shelf:cat')
        if g: usedc[k] = usedc.get(k, 0) + 1; fill += g
    pl = [{'sku': s, 'qty': v[0], 'why': v[1], 'name': str((cat.get(s) or {}).get('name', ''))[:16]} for s, v in plan.items()][:60]
    if not kit.testing:
        wr('state/plan.json', pl); wr('state/seen.json', seen); wr('state/market.json', {})
        wr('state/cap.json', {'target': target, 'brake': brake, 'stock_cost': scost, 'shelf_target': tcount, 'units': len(us), 't': now})
    res.update({'sold_1h': n1, 'rev_1h': rev1, 'cost_1h': cost1, 'sold_3h': sum(s3.values()), 'target': target, 'brake': brake, 'waste6h': waste,
                'shelf': {'units': len(us), 'target': tcount, 'top': top, 'top_shop': tops, 'missing': miss, 'planned_new': fill},
                'unserved': sorted(cnt.items(), key=lambda x: -x[1])[:5], 'plan_n': len(pl),
                'plan': [[p['sku'], p['qty'], p['why'], p['name'][:10]] for p in pl[:14]]})
    return res
