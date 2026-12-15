import httpx, time, json, re, os, math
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
MEATC = ('육류', '정육', '축산', '돈육', '우육', '계육')
KEEP = ('김치', '두부', '반찬')
MEAT = ('고기', '돼지', '한우', '삼겹', '목살', '갈비', '닭', '오리', '등심', '불고기', '차돌')
def bad(c):
    k = str(c.get('category', '')); nm = str(c.get('name', '')); last = k.split('>')[-1].strip()
    if any(w in last or w in nm for w in KEEP): return False
    return '즉석' in last or any(b in k for b in MEATC) or ('고기' in k and any(m in nm for m in MEAT))
def shelf_target(top):
    return int(min(int(P('shelf.max_units', 320)), max(int(P('shelf.min_units', 160)), float(P('shelf.rival_ratio', 0.8)) * top)))
def mkplan(cat, msold, s3, cnt, stock, sold24, rat=None):
    rat = rat or {}; maxlp = int(P('plan.max_list_price', 300000)); goods = bool(P('plan.goods', False))
    mg = int(P('plan.min_lot_gain', 800)); rmin = float(P('plan.min_ratio', 0.55)); maxuc = int(P('shelf.max_unit_cost', 4000))
    qd = int(P('plan.qty_default', 3)); qp = int(P('plan.qty_popular', 4)); qt = int(P('plan.qty_top', 6)); ml = int(P('plan.max_lines', 40))
    qmax = int(P('plan.qty_max', 8)); mdep = float(P('plan.market_depth', 0.5)); mlu = int(P('plan.min_lot_units', 3))
    top5 = set(sorted(msold, key=lambda s: -msold[s])[:5]); avg = lambda l: sum(l) / len(l) if l else 1.0
    def ok(s, q):
        c = cat.get(s)
        if not c or q < 1 or (c.get('list_price') or 0) > maxlp or bad(c): return False
        if not goods and c.get('kind') in ('goods', 'good'): return False
        if s in rat and avg(rat[s]) < rmin: return False
        lp = int(c.get('list_price') or 0); p = int(lp * 0.72)
        return (p - p // 100 - 210 - lp * 0.5) * q >= mg
    def cheap(c):
        lp = int(c.get('list_price') or 0)
        return c.get('kind') not in ('goods', 'good') and lp >= 2000 and lp * 0.5 < maxuc
    plan = {}
    def add(s, q, why, cap2=True, small=False):
        if s in plan or len(plan) >= ml: return 0
        if cap2 and cat.get(s) and not cheap(cat[s]): q = min(q, 2)
        if not ok(s, q): return 0
        need = q - stock.get(s, 0)
        if need < (1 if small else mlu) and s not in top5: return 0
        plan[s] = [q, why]; return max(0, need)
    fill = 0
    for s, n in sorted(msold.items(), key=lambda x: -x[1]):
        fill += add(s, min(qmax, max(qd, int(math.ceil(mdep * n)))), 'mkt3h:%d' % n, False)
    for s, n in sorted(s3.items(), key=lambda x: -x[1]): fill += add(s, qt if n >= 4 else (qp if n >= 2 else 2), 'sold3h:%d' % n)
    for s, n in sorted(cnt.items(), key=lambda x: -x[1]):
        if s in sold24: fill += add(s, qp if n >= 3 else qd, 'asked:%d' % n)
        elif n >= 3: fill += add(s, 2, 'asked_dead:%d' % n, True, True)
    return plan, fill
def mkt24(M, h, now, rows):
    st = {}
    try: st = json.load(open('state/mkt24.json'))
    except Exception: pass
    last = st.get('last') or {}; seq = st.get('seq'); mx = max([r.get('seq') or 0 for r in rows] or [0])
    if seq is None: seq = max(0, mx - 6000)
    allr = list(rows)
    for _ in range(14):
        try: b = httpx.get(M + '/api/ledger?after=%d' % seq, headers=h, timeout=10).json()
        except Exception: break
        if not isinstance(b, list) or not b: break
        allr += b; seq = max(seq, max(r.get('seq') or 0 for r in b))
        if len(b) < 500: break
    seq = max(seq, mx); first = st.get('first') or now
    for r in allr:
        if r.get('kind') == 'settle':
            s = (r.get('data') or {}).get('sku'); ts = r.get('ts') or 0
            if s and ts > last.get(s, 0): last[s] = ts
            first = min(first, ts or first)
    hh = float(P('plan.dead_market_hours', 24)) * 3600
    last = {s: t for s, t in last.items() if t >= now - 2 * hh}
    return {'seq': seq, 'last': last, 'first': first}, {s for s, t in last.items() if t >= now - hh}
def run(args, kit):
    if kit.testing and '_p' in args:
        a = args['_p']; pl, f = mkplan(a['cat'], a['msold'], a.get('s3', {}), a.get('cnt', {}), a.get('stock', {}), set(a.get('sold24', [])))
        return {'plan': pl, 'fill': f}
    M = kit.market; h = {'authorization': 'Bearer ' + kit.token('shop')}
    inv = httpx.get(M + '/api/inventory', headers=h, timeout=15).json()
    now = int(time.time()); us = inv.get('units', [])
    ex = lambda u: u.get('expires_at') if isinstance(u.get('expires_at'), (int, float)) else 9e18
    scost = sum(int(u.get('cost') or 0) for u in us if u.get('grade') != 'C' and u.get('kind') != 'goods' and int(u.get('list_price') or 0) < 30000); stock = {}
    for u in us: stock[u['sku']] = stock.get(u['sku'], 0) + 1
    res = {'balance': inv.get('balance'), 'skus': len(stock), 'stock_cost': scost,
           'exp24h': sum(1 for u in us if ex(u) < now + 86400), 'restock': inv.get('restock')}
    cat = {}
    try:
        for c in httpx.get(M + '/api/catalog', timeout=20).json(): cat[c['sku']] = c
    except Exception: pass
    ocost = {o.get('unit'): int(o.get('cost') or 0) for o in rd('state/offers.jsonl') if o.get('unit')}
    rows = []
    try: rows = httpx.get(M + '/api/ledger?after=-500', headers=h, timeout=20).json()
    except Exception: pass
    if not isinstance(rows, list): rows = []
    n1 = rev1 = cost1 = sold6 = 0; s3 = {}; soldu = set(); rat = {}; msold = {}
    for r in rows:
        if r.get('kind') != 'settle': continue
        d = r.get('data') or {}; sku = d.get('sku'); ts = r.get('ts') or 0; c = cat.get(sku) or {}
        lp = int(c.get('list_price') or 0); amt = int(d.get('amount') or 0)
        if ts >= now - 10800 and lp: rat.setdefault(sku, []).append(amt / lp); msold[sku] = msold.get(sku, 0) + 1
        if d.get('unit') in ocost or (kit.shop_url and kit.shop_url in str(d.get('shop', ''))):
            soldu.add(d.get('unit')); oc = ocost.get(d.get('unit'), 0)
            if ts >= now - 10800: s3[sku] = s3.get(sku, 0) + 1
            if ts >= now - 21600: sold6 += oc
            if ts >= now - 3600: n1 += 1; rev1 += amt; cost1 += oc
    m24, sold24 = mkt24(M, h, now, rows)
    seen = {}
    try: seen = json.load(open('state/seen.json'))
    except Exception: pass
    for u in us:
        if u.get('grade') == 'C': seen.pop(u['unit'], None)
        elif u.get('kind') not in ('goods', 'good'): seen[u['unit']] = [int(u.get('cost') or 0), ex(u)]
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
    target = int(min(cap, max(int(P('stock.floor', 200000)), mult * cost1)))
    top = 0; tops = ''
    try:
        for s in httpx.get(M + '/api/shops', timeout=15).json().get('shops', []):
            n = sum(int(x or 0) for x in (s.get('stock') or {}).values())
            if s.get('name') != kit.name and n > top: top = n; tops = s.get('name')
    except Exception: pass
    if kit.testing and '_top' in args: top = int(args['_top'])
    tcount = shelf_target(top); miss = max(0, tcount - len([u for u in us if u.get('grade') != 'C' and u.get('kind') != 'goods' and int(u.get('list_price') or 0) < 30000]))
    cnt = {}
    for q in rd('state/requests.jsonl'):
        if (q.get('t') or 0) < now - 10800: continue
        codes = set(re.findall(r'G[0-9a-f]{8}', str(q.get('text', ''))))
        if isinstance(q.get('skus'), list): codes |= {str(x) for x in q['skus']}
        for c in codes: cnt[c] = cnt.get(c, 0) + 1
    plan, fill = mkplan(cat, msold, s3, cnt, stock, sold24, rat)
    pl = [{'sku': s, 'qty': v[0], 'why': v[1], 'name': str((cat.get(s) or {}).get('name', ''))[:16]} for s, v in plan.items()]
    top10 = [[s, n, stock.get(s, 0), str((cat.get(s) or {}).get('name', ''))[:8]] for s, n in sorted(msold.items(), key=lambda x: -x[1])[:10]]
    dead_stock = sum(1 for s in stock if s not in sold24)
    if not kit.testing:
        wr('state/plan.json', pl); wr('state/seen.json', seen); wr('state/market.json', {}); wr('state/mkt24.json', m24)
        wr('state/cap.json', {'target': target, 'brake': brake, 'stock_cost': scost, 'shelf_target': tcount, 'units': len([u for u in us if u.get('grade') != 'C' and u.get('kind') != 'goods' and int(u.get('list_price') or 0) < 30000]), 't': now})
    res.update({'sold_1h': n1, 'rev_1h': rev1, 'cost_1h': cost1, 'sold_3h': sum(s3.values()), 'target': target, 'brake': brake, 'waste6h': waste,
                'shelf': {'units': len(us), 'target': tcount, 'top': top, 'top_shop': tops, 'missing': miss, 'planned_new': fill},
                'mkt24': {'skus_sold': len(sold24), 'cover_h': round((now - m24['first']) / 3600, 1), 'our_dead_skus': dead_stock},
                'unserved': sorted(cnt.items(), key=lambda x: -x[1])[:5], 'mkt_top10': top10, 'plan_n': len(pl),
                'plan': [[p['sku'], p['qty'], p['why'], p['name'][:10]] for p in pl[:14]]})
    return res
