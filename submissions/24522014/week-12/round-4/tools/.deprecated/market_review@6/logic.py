import json, time, httpx

def _waste(supply):
    out = {}
    for x in supply:
        if isinstance(x, dict) and x.get('sku'):
            w = x.get('our_waste') if (x.get('our_sup') or 0) >= 3 else None
            if w is None:
                w = x.get('waste')
            out[x['sku']] = float(w or 0)
    return out

def _sold(R, me, now):
    out = {}
    for r in R:
        if isinstance(r, list) and len(r) >= 4 and r[1] == me and float(r[0] or 0) >= now - 86400:
            out[r[3]] = out.get(r[3], 0) + 1
    return out

def _ts(v):
    v = float(v or 0)
    return v / 1000 if v > 1e11 else v

def _k(r):
    return r.get('type') or r.get('kind')

def _med(xs):
    xs = sorted(xs)
    n = len(xs)
    if not n:
        return 0
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) // 2

def _load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default

def _lines(path):
    out = []
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except Exception:
                        pass
    except Exception:
        pass
    return out

def _norm(u):
    return str(u or '').rstrip('/')

def analyze(rows, catalog, inv, me, me_url, demand, prev_urls, now, waste=None, sold=None):
    c6, c1 = now - 6 * 3600, now - 3600
    food = {c['sku'] for c in catalog if c.get('kind') == 'food'}
    names = {c['sku']: c.get('name', '') for c in catalog}
    shelf = {c['sku']: float(c.get('shelf_hours') or 0) for c in catalog}
    our = set(_norm(u) for u in prev_urls) | {_norm(me_url)}
    for r in rows:
        d = r.get('data', {})
        if _k(r) == 'join' and d.get('name') == me and d.get('url'):
            our.add(_norm(d['url']))
    recent = [r for r in rows if _ts(r.get('ts')) >= c6]
    settles = [r for r in recent if _k(r) == 'settle' and not r.get('sealed') and not r.get('data', {}).get('sealed')]
    cost_by, unit_cost = {}, {}
    for r in recent:
        d = r.get('data', {})
        if _k(r) != 'supply':
            continue
        qty = d.get('qty') or 0
        if qty and d.get('sku'):
            cost_by.setdefault(d['sku'], []).append(d.get('total', 0) / qty)
        for u, c in (d.get('unit_cost') or {}).items():
            unit_cost[u] = c
    by = {}
    for r in settles:
        d = r['data']
        if d.get('sku') in food:
            by.setdefault(d['sku'], []).append(d.get('amount', 0))
    total_food_n = sum(len(v) for v in by.values())
    units = inv.get('units', []) if isinstance(inv, dict) else inv
    held = {u.get('sku') for u in units if u.get('sku') in food}
    cover = sum(len(by[s]) for s in held if s in by) / total_food_n if total_food_n else 0
    ours = [r for r in settles if _norm(r['data'].get('shop')) in our]
    o1 = [r for r in ours if _ts(r.get('ts')) >= c1]
    def prof(r):
        d = r['data']
        c = unit_cost.get(d.get('unit'))
        if c is None:
            c = _med(cost_by.get(d.get('sku'), []))
        return d.get('amount', 0) * 0.99 - 210 - c
    p6 = sum(prof(r) for r in ours)
    exp6 = sum(float(r.get('data', {}).get('cost', 0) or 0) for r in recent if _k(r) == 'expire' and (r.get('data', {}).get('shop') == me or _norm(r.get('data', {}).get('shop')) in our))
    cut = exp6 > max(0, p6)
    lim = 0.25
    plan = []
    for sku, prices in by.items():
        n, med = len(prices), _med(prices)
        cost = _med(cost_by.get(sku, []))
        profit = med * 0.99 - 210 - cost
        w = (waste or {}).get(sku, 0)
        sh = shelf.get(sku, 0)
        s24 = int((sold or {}).get(sku, 0))
        if profit < 150 or n < 2 or w >= lim or sh < 96 or (n < 5 and s24 < 1):
            continue
        tg = (5 if s24 >= 3 or (sh >= 720 and n >= 20) else 3) if sh >= 168 else 2
        plan.append({'sku': sku, 'name': names.get(sku, '')[:12], 'target': tg, 'max_unit_cost': min(30000, int((med * 0.99 - 210) / 1.1)), 'n': n, 'med': med, 'cost': int(cost), 'score': n * profit * (1 - w)})
    plan.sort(key=lambda x: -x['score'])
    plan = plan[:30]
    unsold_food = sum(u.get('cost', 0) for u in units if u.get('sku') in food)
    nonfood = sum(u.get('cost', 0) for u in units if u.get('sku') not in food)
    dem6 = [d for d in demand if _ts(d.get('time')) >= c6] if isinstance(demand, list) else []
    none_words = [str(d.get('text', ''))[:20] for d in dem6 if d.get('sku') in (None, '', 'none')][:10]
    return {'now': now, 'our_urls': sorted(our), 'settles6': len(settles), 'our_sales6': len(ours), 'our_sales1': len(o1), 'our_profit6': round(p6), 'our_expired6': round(exp6), 'cut': cut, 'waste_limit': lim, 'sold24': sold or {}, 'our_profit1': round(sum(prof(r) for r in o1)), 'share6': round(len(ours) / len(settles), 3) if settles else 0, 'cover': round(cover, 3), 'demand6': len(dem6), 'demand_none_words': none_words, 'unsold_food_cost': unsold_food, 'nonfood_cost': nonfood, 'storage_per_hour': round(nonfood * 0.005), 'plan': plan}

def _unseal(kit, rows, ours, fake=None, kind=lambda r: r.get('kind')):
    """Our own sealed settles get their data back from GET /api/ledger/sealed (our shop token); kept in our_sealed.json."""
    ours = {str(u).rstrip('/') for u in ours if u}
    try:
        C = dict(fake) if fake is not None else json.load(open('our_sealed.json', encoding='utf-8'))
    except Exception:
        C = {}
    new = False
    for r in rows:
        d = r.get('data') or {}
        if kind(r) != 'settle' or not d.get('sealed') or str(d.get('shop', '')).rstrip('/') not in ours:
            continue
        k = str(r.get('seq'))
        if k not in C and fake is None:
            try:
                import httpx
                x = httpx.get(kit.market + '/api/ledger/sealed', params={'seq': r.get('seq')}, headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15).json()
                x = x[0] if isinstance(x, list) and x else x
                if isinstance(x, dict) and isinstance(x.get('data'), dict):
                    C[k] = x['data']; new = True
            except Exception:
                pass
        if k in C:
            r['data'] = dict(C[k], shop=d.get('shop'), opened=True)
    if new and fake is None:
        with open('our_sealed.json', 'w', encoding='utf-8') as f:
            json.dump(C, f, ensure_ascii=False)
    return rows

def run(args, kit):
    now = int(args.get('test_now', time.time())) if kit.testing else int(time.time())
    prev = _load('review.json', {})
    if not isinstance(prev, dict):
        prev = {}
    prev_urls = prev.get('our_urls', [])
    old_start = prev.get('start_seq', 4500)
    if kit.testing and args.get('fixture'):
        fx = args['fixture']
        rows, catalog, inv = fx['rows'], fx['catalog'], fx['inv']
        demand = fx.get('demand', [])
        prev_urls = fx.get('prev_urls', prev_urls)
        waste, sold = fx.get('waste', {}), fx.get('sold', {})
    else:
        h = {'authorization': 'Bearer ' + kit.token('shop')}
        catalog = httpx.get(kit.market + '/api/catalog', headers=h, timeout=30).json()
        if isinstance(catalog, dict):
            catalog = catalog.get('items', [])
        inv = httpx.get(kit.market + '/api/inventory', headers=h, timeout=30).json()
        after = old_start
        rows = []
        while True:
            part = httpx.get(kit.market + '/api/ledger', params={'after': after}, headers=h, timeout=30).json()
            rows.extend(part)
            if len(part) < 500:
                break
            after = part[-1]['seq']
        demand = _lines('demand_log.json')
        waste = _waste(_load('market_intel.json', {}).get('supply', []))
        sold = _sold(_load('intel_cache.json', {}).get('R', []), kit.name, now)
    ours = set(prev_urls) | {kit.shop_url} | {str(r.get('data', {}).get('url', '')) for r in rows if _k(r) == 'join' and r.get('data', {}).get('name') == kit.name}
    _unseal(kit, rows, ours, args['fixture'].get('sealed', {}) if (kit.testing and args.get('fixture')) else None, _k)
    out = analyze(rows, catalog, inv, kit.name, kit.shop_url, demand, prev_urls, now, waste, sold)
    plan = out.pop('plan')
    out['plan_top12'] = plan[:12]
    if not kit.testing:
        seqs = [r.get('seq') for r in rows if _ts(r.get('ts')) >= now - 6 * 3600 and r.get('seq') is not None]
        start_seq = min(seqs) if seqs else old_start
        stock = [{k: p[k] for k in ('sku', 'name', 'target', 'max_unit_cost', 'n', 'med', 'cost')} for p in plan]
        with open('review.json', 'w', encoding='utf-8') as f:
            json.dump({'time': now, 'start_seq': start_seq, **out}, f, ensure_ascii=False)
        with open('stock_plan.json', 'w', encoding='utf-8') as f:
            json.dump(stock, f, ensure_ascii=False)
        with open('price_hint.json', 'w', encoding='utf-8') as f:
            json.dump({'time': now, 'food_med': {p['sku']: p['med'] for p in plan}}, f, ensure_ascii=False)
    return out
