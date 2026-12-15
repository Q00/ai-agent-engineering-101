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
    cat = str(c.get('category', '')); nm = str(c.get('name', ''))
    if any(b in cat for b in BADC): return True
    return '고기' in cat and any(m in nm for m in MEAT)
def run(args, kit):
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    inv = httpx.get(kit.market + '/api/inventory', headers=h, timeout=15).json()
    now = int(time.time()); us = inv.get('units', [])
    ex = lambda u: u.get('expires_at') if isinstance(u.get('expires_at'), (int, float)) else 9e18
    scost = sum(int(u.get('cost') or 0) for u in us); stock = {}
    for u in us: stock[u['sku']] = stock.get(u['sku'], 0) + 1
    res = {'balance': inv.get('balance'), 'units': len(us), 'skus': len(stock), 'stock_cost': scost,
           'exp24h': sum(1 for u in us if ex(u) < now + 86400), 'restock': inv.get('restock'), 'now': now}
    cat = {}
    try:
        for c in httpx.get(kit.market + '/api/catalog', timeout=20).json(): cat[c['sku']] = c
    except Exception: pass
    ocost = {o.get('unit'): int(o.get('cost') or 0) for o in rd('state/offers.jsonl') if o.get('unit')}
    rows = []
    try: rows = httpx.get(kit.market + '/api/ledger?after=-500', headers=h, timeout=20).json()
    except Exception: pass
    n1 = rev1 = cost1 = sold6 = 0; s3 = {}; soldu = set(); rat = {}; msold = {}; csold = {}; crat = {}
    for r in rows if isinstance(rows, list) else []:
        if r.get('kind') != 'settle': continue
        d = r.get('data') or {}; sku = d.get('sku'); ts = r.get('ts') or 0; c = cat.get(sku) or {}
        lp = int(c.get('list_price') or 0); amt = int(d.get('amount') or 0)
        if ts >= now - 10800 and lp:
            rat.setdefault(sku, []).append(amt / lp); msold[sku] = msold.get(sku, 0) + 1
            k = c.get('category', '?'); csold[k] = csold.get(k, 0) + 1; crat.setdefault(k, []).append(amt / lp)
        if d.get('unit') in ocost or (kit.shop_url and kit.shop_url in str(d.get('shop', ''))):
            soldu.add(d.get('unit'))
            if ts >= now - 10800: s3[sku] = s3.get(sku, 0) + 1
            if ts >= now - 21600: sold6 += ocost.get(d.get('unit'), 0)
            if ts >= now - 3600: n1 += 1; rev1 += amt; cost1 += ocost.get(d.get('unit'), 0)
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
    res.update({'sold_1h': n1, 'rev_1h': rev1, 'cost_1h': cost1, 'sold_3h': sum(s3.values()), 'target': target,
                'brake': brake, 'waste6h': waste})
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
    plan = []; sn = set()
    for s in sorted(s3, key=lambda s: -s3[s]):
        hold = min(qmax, max(1, -(-s3[s] // 3) + 1)); have = stock.get(s, 0)
        if have <= s3[s] * 2 / 9 and ok(s, hold - have):
            plan.append({'sku': s, 'qty': hold, 'why': 'top3h'}); sn.add(s)
    for s in sorted(cnt, key=lambda s: -cnt[s]):
        if s not in sn and stock.get(s, 0) == 0 and ok(s, 1):
            plan.append({'sku': s, 'qty': 2 if cnt[s] >= 3 else 1, 'why': 'unserved'}); sn.add(s)
    bycat = {}
    for s, c in cat.items(): bycat.setdefault(c.get('category', '?'), []).append(s)
    for k in sorted(csold, key=lambda k: -csold[k]):
        if avg(crat.get(k, [])) < rmin: continue
        sold = sorted([s for s in msold if (cat.get(s) or {}).get('category') == k], key=lambda s: -msold[s])
        rest = [s for s in bycat.get(k, []) if 3000 <= int(cat[s].get('list_price') or 0) <= 35000]
        rest.sort(key=lambda s: abs(int(cat[s].get('list_price') or 0) - 12000)); n = 0
        for s in sold + rest:
            if n >= 3: break
            if s in sn or stock.get(s, 0): continue
            q = 2 if int(cat[s].get('list_price') or 0) < 8000 else 1
            if ok(s, q): plan.append({'sku': s, 'qty': q, 'why': 'cat'}); sn.add(s); n += 1
    plan = plan[:int(P('plan.max_rows', 30))]
    if not kit.testing:
        wr('state/plan.json', plan); wr('state/seen.json', seen)
        wr('state/cap.json', {'target': target, 'cap': cap, 'brake': brake, 't': now})
    res['unserved_top5'] = sorted(cnt.items(), key=lambda x: -x[1])[:5]
    res['plan'] = ['%s:%d:%s:%s' % (p['sku'], p['qty'], p['why'], str((cat.get(p['sku']) or {}).get('name', ''))[:10]) for p in plan[:22]]
    return res
