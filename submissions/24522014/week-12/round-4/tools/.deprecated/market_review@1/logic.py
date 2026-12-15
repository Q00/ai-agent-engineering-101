import json, time, httpx

TARGETS = {'Gab7c8b3d': 20, 'G02f9f99c': 3, 'G1f5bc355': 2}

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

def analyze(rows, catalog, inv, me, now):
    c6, c1 = now - 6 * 3600, now - 3600
    food = {c['sku'] for c in catalog if c.get('kind') == 'food'}
    names = {c['sku']: c.get('name', '') for c in catalog}
    recent = [r for r in rows if _ts(r.get('ts')) >= c6]
    settles = [r for r in recent if _k(r) == 'settle' and not r.get('sealed') and not r.get('data', {}).get('sealed')]
    cost_by, our_units = {}, set()
    for r in recent:
        if _k(r) != 'supply':
            continue
        d = r.get('data', {})
        qty = d.get('qty') or 0
        if qty and d.get('sku'):
            cost_by.setdefault(d['sku'], []).append(d.get('total', 0) / qty)
        if d.get('shop') == me:
            our_units.update(d.get('units') or [])
    by = {}
    for r in settles:
        d = r['data']
        if d.get('sku') in food:
            by.setdefault(d['sku'], []).append(d.get('amount', 0))
    plan = []
    for sku, prices in by.items():
        n, med = len(prices), _med(prices)
        cost = _med(cost_by.get(sku, []))
        profit = med * 0.99 - 210 - cost
        if profit < 300 or n < 2:
            continue
        plan.append({'sku': sku, 'name': names.get(sku, '')[:12], 'target': TARGETS.get(sku, 1), 'max_unit_cost': min(30000, int((med * 0.99 - 210) / 1.1)), 'n': n, 'med': med, 'cost': int(cost), 'score': n * profit})
    plan.sort(key=lambda x: -x['score'])
    plan = plan[:30]
    ours = [r for r in settles if r['data'].get('unit') in our_units]
    o1 = [r for r in ours if _ts(r.get('ts')) >= c1]
    def prof(r):
        d = r['data']
        return d.get('amount', 0) * 0.99 - 210 - _med(cost_by.get(d.get('sku'), []))
    units = inv.get('units', []) if isinstance(inv, dict) else inv
    held = {u.get('sku') for u in units if u.get('sku') in food}
    cover = len(held & set(by)) / len(by) if by else 0
    unsold_food = sum(u.get('cost', 0) for u in units if u.get('sku') in food)
    nonfood = sum(u.get('cost', 0) for u in units if u.get('sku') not in food)
    return {'now': now, 'settles6': len(settles), 'our_sales6': len(ours), 'our_sales1': len(o1), 'our_profit6': round(sum(prof(r) for r in ours)), 'our_profit1': round(sum(prof(r) for r in o1)), 'share6': round(len(ours) / len(settles), 3) if settles else 0, 'cover': round(cover, 3), 'unsold_food_cost': unsold_food, 'nonfood_cost': nonfood, 'storage_per_hour': round(nonfood * 0.005), 'plan': plan}

def run(args, kit):
    now = int(time.time())
    after = 4500
    if kit.testing and args.get('fixture'):
        fx = args['fixture']
        rows, catalog, inv = fx['rows'], fx['catalog'], fx['inv']
    else:
        h = {'authorization': 'Bearer ' + kit.token('shop')}
        catalog = httpx.get(kit.market + '/api/catalog', headers=h, timeout=30).json()
        if isinstance(catalog, dict):
            catalog = catalog.get('items', [])
        inv = httpx.get(kit.market + '/api/inventory', headers=h, timeout=30).json()
        after = _load('review.json', {}).get('start_seq', 4500)
        rows = []
        while True:
            part = httpx.get(kit.market + '/api/ledger', params={'after': after}, headers=h, timeout=30).json()
            rows.extend(part)
            if len(part) < 500:
                break
            after = part[-1]['seq']
    out = analyze(rows, catalog, inv, kit.name, now)
    dem = _load('demand_log.json', [])
    if isinstance(dem, list):
        dr = [d for d in dem if _ts(d.get('ts')) >= now - 6 * 3600]
        out['demand6'] = len(dr)
        out['demand_none_words'] = [str(d.get('text', ''))[:20] for d in dr if d.get('sku') in (None, 'none')][:10]
    out['plan_top12'] = out['plan'][:12]
    if not kit.testing:
        seqs = [r.get('seq') for r in rows if _ts(r.get('ts')) >= now - 6 * 3600 and r.get('seq') is not None]
        start_seq = min(seqs) if seqs else after
        stock = [{k: p[k] for k in ('sku', 'name', 'target', 'max_unit_cost', 'n', 'med', 'cost')} for p in out['plan']]
        with open('review.json', 'w', encoding='utf-8') as f:
            json.dump({'time': now, 'start_seq': start_seq, **{k: v for k, v in out.items() if k != 'plan'}}, f, ensure_ascii=False)
        with open('stock_plan.json', 'w', encoding='utf-8') as f:
            json.dump(stock, f, ensure_ascii=False)
        with open('price_hint.json', 'w', encoding='utf-8') as f:
            json.dump({'time': now, 'food_med': {p['sku']: p['med'] for p in out['plan']}}, f, ensure_ascii=False)
    out.pop('plan', None)
    return out
