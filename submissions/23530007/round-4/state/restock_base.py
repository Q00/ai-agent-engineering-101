import httpx, time, json, os, math
from datetime import datetime
PEND = 'state/pending_supply.json'
WS = 'state/win_spend.json'
MG = {'A': 0.8, 'B': 0.7, 'C': 0.58}
def P(path, d):
    try:
        v = json.load(open('ops/params.json', encoding='utf-8'))
        for k in path.split('.'): v = v[k]
        return v if isinstance(v, type(d)) or (isinstance(d, float) and isinstance(v, int)) else d
    except Exception: return d
def ts(v):
    if isinstance(v, (int, float)): return float(v)
    try: return datetime.fromisoformat(str(v).replace('Z', '+00:00')).timestamp()
    except Exception: return None
def log(kit, row):
    if kit.testing: return
    try:
        with open('state/buys.jsonl', 'a', encoding='utf-8') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')
    except Exception: pass
def lpend():
    try: return [x for x in json.load(open(PEND)) if isinstance(x, dict) and x.get('quote') and x.get('tx')]
    except Exception: return []
def spend(kit, v):
    if kit.testing: return
    json.dump(v[-50:], open(PEND + '.tmp', 'w')); os.replace(PEND + '.tmp', PEND)
def wload():
    try:
        d = json.load(open(WS)); return d if isinstance(d, dict) else {}
    except Exception: return {}
def wsave(kit, d):
    if kit.testing: return
    try: json.dump(d, open(WS + '.tmp', 'w')); os.replace(WS + '.tmp', WS)
    except Exception: pass
def wprev(d, k):
    e = d.get(k) if isinstance(d.get(k), dict) else {}
    try: return int(e.get('all', 0) or 0), int(e.get('fast', 0) or 0), int(e.get('fill', 0) or 0)
    except Exception: return 0, 0, 0
def gate(units, starget, scost, cap, ceil):
    if units < starget: return 'ceiling' if scost >= ceil else 'go'
    return 'target' if scost >= cap else 'go'
def fastl(pj, have):
    top = int(P('stock.fast_top', 8)); cov = float(P('stock.fast_cover_hours', 3)); sh = float(P('stock.fast_share', 0.4))
    rows = []
    for p in pj or []:
        try:
            w = str(p.get('why') or '')
            if w.startswith('mkt3h:'): rows.append((p['sku'], int(w.split(':')[1])))
        except Exception: pass
    rows.sort(key=lambda r: -r[1]); out = []
    for s, n in rows[:top]:
        need = max(2, math.ceil(n * sh / 3.0 * cov)); miss = need - have.get(s, 0)
        if miss > 0: out.append([s, max(3, miss), 3])
    return out
def ownfast(plan, have):
    out = []
    for p in plan or []:
        try:
            if isinstance(p, dict) and p.get('fast') and p.get('sku'):
                m = int(p.get('qty', 0)) - have.get(p['sku'], 0)
                if m > 0: out.append([p['sku'], max(3, min(12, m)), 3])
        except Exception: pass
    return out
def fillers(cat, have, n, sold=()):
    c = [x for x in cat if x.get('kind') == 'food' and (x.get('shelf_hours') or 0) >= 720 and 2500 <= int(x.get('list_price') or 0) <= 4000 and not have.get(x.get('sku'))]
    c.sort(key=lambda x: (x.get('sku') not in sold, -int(x.get('list_price') or 0)))
    out, cs = [], set()
    for x in c:
        k = str(x.get('category', ''))
        if k in cs: continue
        cs.add(k); out.append(x['sku'])
        if len(out) >= n: break
    return out
def verdict(units, kind, shh, now):
    m48 = float(P('quote.fresh48_min_hours', 12)); m168 = float(P('quote.fresh168_min_hours', 30))
    ml = float(P('quote.long_min_days', 5)) * 24; skipg = P('quote.skip_goods_grade', ['C'])
    b = 0
    for u in units:
        if kind == 'food':
            e = ts(u.get('expires_at'))
            if e is None: continue
            left = (e - now) / 3600
            if (shh and shh <= 48 and left < m48) or (48 < shh <= 168 and left < m168) or (shh > 168 and left < ml): b += 1
        elif u.get('grade') in skipg: return 'grade'
    return 'ok' if b * 4 <= max(1, len(units)) else 'expiry'
def run(args, kit):
    if kit.testing and '_gate' in args:
        g = args['_gate']; return {'gate': gate(g['units'], g['shelf_target'], g['scost'], g['cap'], g['ceil'])}
    if kit.testing and '_v' in args:
        v = args['_v']; return {'v': verdict(v['units'], v['kind'], v['shh'], time.time())}
    if kit.testing and '_f' in args:
        f = args['_f']; return {'f': fillers(f['cat'], f['have'], f['n'])}
    if kit.testing and '_fast' in args:
        f = args['_fast']; return {'fast': fastl(f['pj'], f['have'])}
    if kit.testing and '_own' in args:
        f = args['_own']; return {'own': ownfast(f['plan'], f['have'])}
    if kit.testing and '_win' in args:
        f = args['_win']; return {'win': list(wprev(f['d'], f['k']))}
    t0 = time.time(); dl = t0 + 155
    c = httpx.Client(base_url=kit.market, headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=12)
    w = c.get('/api/restock').json()
    if kit.testing: return {'test': True, 'open': w.get('open'), 'pend': len(lpend())}
    pend = lpend(); fixed = []
    for x in list(pend):
        if time.time() - x.get('t', 0) > 3600: pend.remove(x); continue
        try:
            r = c.post('/api/supply', json={'quote': x['quote'], 'tx_hash': x['tx']}); fixed.append([x.get('sku'), r.status_code])
            if r.status_code < 500:
                pend.remove(x)
                if r.status_code == 200: log(kit, {'t': int(time.time()), 'sku': x.get('sku'), 'total': x.get('total'), 'took': True, 'late': True})
        except Exception: pass
    spend(kit, pend)
    if not w.get('open'):
        d = (w.get('opens_at') or 0) - time.time()
        if d > 10: return {'open': False, 'opens_at': w.get('opens_at'), 'fixed': fixed}
        if 0 <= d <= 10:
            time.sleep(d + 1)
            for _ in range(8):
                w = c.get('/api/restock').json()
                if w.get('open'): break
                time.sleep(1.5)
        if not w.get('open'): return {'open': False, 'opens_at': w.get('opens_at'), 'fixed': fixed}
    dl = t0 + 192
    stop = min((w.get('closes_at') or time.time() + 170) - 15, dl - 20)
    wk = str(int(float(w.get('closes_at') or 0))); wd = wload()
    wd = {k: v for k, v in wd.items() if isinstance(v, dict) and float(v.get('t', 0) or 0) > time.time() - 86400}
    pa, pf, pl = wprev(wd, wk)
    maxs = int(args.get('max_spend', 3000000)) - pa
    reserve = int(P('stock.wallet_reserve', 1500000)); ceil = int(P('stock.ceiling', 1500000)); mgain = int(P('plan.min_lot_gain', 800))
    fbud = int(P('stock.fast_budget', 250000)) - pf
    try: pj = json.load(open('state/plan.json'))
    except Exception: pj = []
    norm = lambda pl: [(p['sku'], int(p.get('qty', 1))) for p in pl if isinstance(p, dict) and p.get('sku')]
    plan = norm(args.get('plan') or []); extra = norm(pj) if plan else []
    if not plan: plan = norm(pj)
    try: cj = json.load(open('state/cap.json'))
    except Exception: cj = {}
    cap = max(200000, min(int(cj.get('target') or 200000), ceil)); starget = max(int(cj.get('shelf_target') or 0), int(P('shelf.min_units', 0)))
    inv = c.get('/api/inventory').json(); us = inv.get('units', [])
    have = {}; scost = sum(int(u.get('cost') or 0) for u in us if u.get('grade') != 'C' and u.get('kind') != 'goods' and int(u.get('list_price') or 0) < 30000)
    for u in us: have[u['sku']] = have.get(u['sku'], 0) + 1
    bal = inv.get('balance') or 0; nunits = len([u for u in us if u.get('grade') != 'C' and u.get('kind') != 'goods' and int(u.get('list_price') or 0) < 30000])
    fq = ownfast(args.get('plan') or [], have); fs = {x[0] for x in fq}
    fq += [x for x in fastl(pj, have) if x[0] not in fs]
    if fbud <= 0: fq = []
    fs = {x[0] for x in fq}
    g0 = gate(nunits, starget, scost, cap, ceil)
    if (g0 != 'go' and not fq) or maxs <= 0:
        return {'bought': [], 'spent': 0, 'win_prev': [pa, pf, pl], 'stock_cost': scost, 'units': nunits, 'shelf_target': starget, 'gate': g0, 'fixed': fixed}
    todo = list(fq); fl = []
    if g0 == 'go':
        main = [[s, n - have.get(s, 0), 0] for s, n in plan if s not in fs and n - have.get(s, 0) > 0]
        if nunits < starget: main.sort(key=lambda x: -x[1])
        todo += main; seen = {t[0] for t in todo}
        todo += [[s, n - have.get(s, 0), 0] for s, n in extra if s not in seen and n - have.get(s, 0) > 0]
    cl = c.get('/api/catalog').json(); cm = {x['sku']: x for x in cl}
    fc = P('shelf.filler', {}); lotu = max(1, min(20, int(fc.get('lot_units', 15)))); fmax = int(fc.get('max_cost', 250000)) - pl
    miss = starget - nunits; nfl = min(int(fc.get('max_lots', 5)), -(-miss // lotu)) if (miss > 0 and g0 == 'go' and fmax > 0) else 0
    try: sold = set(json.load(open('state/market.json')).keys())
    except Exception: sold = set()
    fl = fillers(cl, have, nfl, sold) if nfl > 0 else []
    nmain = len(todo); todo += [[s, lotu, 2] for s in fl]; fspent = 0; qspent = 0
    spent = 0; got = 0; bought = []; skipped = []; last = 0; nq = 0; i = 0
    while i < len(todo) and nq < 15:
        if i < nmain and nq >= 15 - len(fl): i = nmain
        if i >= len(todo): break
        s, n, rt = todo[i]; i += 1
        if time.time() + max(0, 10.5 - (time.time() - last)) > stop or spent >= maxs: skipped.append(['rest', 'time']); break
        if rt == 2 and nunits + got >= starget: break
        if rt not in (3, 4):
            g = gate(nunits + got, starget, scost + spent, cap, ceil)
            if g != 'go': skipped.append([s, g]); break
        x = cm.get(s)
        if not x: skipped.append([s, 'nocat']); continue
        if bal - spent < reserve: skipped.append([s, 'reserve']); break
        wt = 10.5 - (time.time() - last)
        if wt > 0: time.sleep(wt)
        last = time.time(); nq += 1
        r = c.post('/api/supply', json={'sku': s, 'qty': n})
        if r.status_code != 402: skipped.append([s, r.status_code]); continue
        q = r.json(); qu = q.get('units', []); lp = int(x.get('list_price') or 0)
        gain = sum(int(lp * MG.get(u.get('grade'), 0.6)) * 99 // 100 - 210 - int(u.get('cost') or 0) for u in qu)
        bad = verdict(qu, x.get('kind'), x.get('shelf_hours') or 0, time.time())
        bad = None if bad == 'ok' else bad
        tot = int(q.get('total') or 0)
        if not bad and gain < mgain: bad = 'gain%d' % gain
        if not bad and spent + tot > maxs: bad = 'winmax'
        if not bad and rt == 2 and fspent + tot > fmax: bad = 'fmax'
        if not bad and rt in (3, 4) and qspent + tot > fbud: bad = 'fbud'
        if not bad and rt in (3, 4) and bal - spent - tot < reserve: bad = 'money'
        if not bad and rt not in (3, 4) and (scost + spent + tot > ceil or bal - spent - tot < reserve): bad = 'money'
        if bad:
            skipped.append([s, n, bad]); log(kit, {'t': int(time.time()), 'sku': s, 'qty': n, 'took': False, 'why': bad})
            if bad in ('expiry', 'fbud') and n > 3 and rt in (0, 3):
                todo.insert(i, [s, 3 if rt == 3 else 2, 1 if rt == 0 else 4])
                if i <= nmain: nmain += 1
            continue
        pay = q.get('pay') or {}
        try: tx = kit.pay(pay['to'], int(pay['wei']), pay.get('data') or '0x', 'shop')
        except Exception as ex: skipped.append([s, 'pay:' + str(ex)[:40]]); continue
        pend.append({'t': time.time(), 'sku': s, 'quote': q.get('quote'), 'tx': tx, 'total': tot}); spend(kit, pend)
        try:
            r2 = c.post('/api/supply', json={'quote': q.get('quote'), 'tx_hash': tx})
            if r2.status_code < 500: pend = [p for p in pend if p.get('tx') != tx]; spend(kit, pend)
            ok = r2.status_code == 200
        except Exception: ok = False
        spent += tot; got += len(qu) or n; bought.append([s, n, tot, ok])
        if rt == 2: fspent += tot
        if rt in (3, 4): qspent += tot
        wd[wk] = {'all': pa + spent, 'fast': pf + qspent, 'fill': pl + fspent, 't': int(time.time())}; wsave(kit, wd)
        log(kit, {'t': int(time.time()), 'sku': s, 'qty': n, 'total': tot, 'took': ok, 'gain': gain, 'filler': rt == 2, 'fast': rt in (3, 4), 'win': wk})
    return {'bought': bought[:20], 'n_lots': len(bought), 'quotes': nq, 'units_added': got, 'spent': spent, 'fast_spent': qspent, 'win_prev': [pa, pf, pl], 'fast_left': fbud - qspent, 'fast': [x[:2] for x in fq], 'gate': g0,
            'filler_skus': fl, 'stock_cost': scost + spent, 'units': nunits + got, 'shelf_target': starget, 'skipped': skipped[:15], 'fixed': fixed}
