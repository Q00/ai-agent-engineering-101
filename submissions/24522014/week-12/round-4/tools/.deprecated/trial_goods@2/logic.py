import httpx, json, time

SKU = 'G0667d440'          # 지누스 그린티 에어 하이브리드 스프링 매트리스 20cm
MAX_COST = 240000          # unit cost cap
MAX_TOTAL = 250000         # quote total cap (cost plus any storage owed)
TRIES = 4
DAY_CAP = 2                # at most this many buys in 24 h
REC = 'trial_goods.json'
# v2 (owner 2026-12-02 "매트리스가 팔리면 한 개씩 다시 매입해줘"): keep at most one mattress in stock; when none is left
# (the last one sold), buy one again. No buy when the inventory cannot be read (an empty answer must not look like "sold").

def _load(p, d):
    try:
        with open(p, encoding='utf-8') as f: return json.load(f)
    except Exception: return d

def _save(p, o):
    with open(p, 'w', encoding='utf-8') as f: json.dump(o, f, ensure_ascii=False, indent=1)

def run(args, kit):
    t = bool(getattr(kit, 'testing', False))
    H = args['test_http'] if t and 'test_http' in args else httpx
    pay = args['test_pay'] if t and 'test_pay' in args else kit.pay
    now = float(args.get('test_now', time.time())) if t else time.time()
    load = (lambda: json.loads(json.dumps(args.get('test_rec') or {}))) if t else (lambda: _load(REC, {}))
    def save(o):
        if t: args['test_saved'] = o
        else: _save(REC, o)
    rec = load()
    if rec.get('stopped'): return {'status': 'stopped', 'detail': rec['stopped']}
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    r = H.get(kit.market + '/api/inventory', headers=h, timeout=20)
    j = r.json() if r.status_code == 200 else None
    if not isinstance(j, dict) or not isinstance(j.get('units'), list) or not j['units']:
        return {'status': 'inventory_unreadable', 'http': r.status_code}
    have = [u for u in j['units'] if u.get('sku') == SKU]
    if have: return {'status': 'in_stock', 'units': len(have), 'bought': rec.get('bought')}
    if rec.get('bought') and not rec['bought'].get('sold_seen'):
        rec['bought']['sold_seen'] = int(now)
        rec['history'] = (rec.get('history') or [])[-19:] + [rec['bought']]
        save(rec)
    day = [b for b in (rec.get('history') or []) + ([rec['bought']] if rec.get('bought') else []) if now - float(b.get('at') or 0) < 86400]
    if len({(b.get('unit'), b.get('at')) for b in day}) >= DAY_CAP:
        return {'status': 'day_cap', 'bought_24h': DAY_CAP}
    rs = H.get(kit.market + '/api/restock', headers=h, timeout=20).json()
    if not rs.get('open'): return {'status': 'closed', 'opens_at': rs.get('opens_at')}
    closes = float(rs['closes_at']); skipped = []
    for _ in range(TRIES):
        if time.time() >= closes - 30: skipped.append('window_closing'); break
        r = H.post(kit.market + '/api/supply', headers=h, json={'sku': SKU, 'qty': 1}, timeout=30)
        if r.status_code == 429:
            time.sleep(float(r.json().get('wait', 10)) + 0.5)
            continue
        if r.status_code != 402: skipped.append('status %s' % r.status_code); continue
        q = r.json(); quote = q.get('quote'); units = q.get('units') or []; p = q.get('pay') or {}
        try: total = float(q.get('total'))
        except Exception: skipped.append('total'); continue
        if not isinstance(quote, str) or len(units) != 1 or not isinstance(units[0], dict): skipped.append('quote_or_units'); continue
        u = units[0]; g = str(u.get('grade'))
        if u.get('kind') != 'goods' or u.get('sku', SKU) != SKU: skipped.append('not_the_sku'); continue
        if g not in ('A', 'B'): skipped.append('grade_' + g); continue
        try: cost = float(u['cost'])
        except Exception: skipped.append('cost'); continue
        if cost > MAX_COST or total > MAX_TOTAL: skipped.append('cap %d/%d' % (cost, total)); continue
        if not isinstance(p.get('to'), str): skipped.append('no_pay_to'); continue
        c = H.get(kit.market + '/api/chain', timeout=20)
        if c.status_code != 200: skipped.append('chain'); continue
        cj = c.json(); ma = cj.get('market_address'); cw = int(cj.get('credit_wei'))
        if not isinstance(ma, str) or p['to'].lower() != ma.lower(): skipped.append('recipient'); continue
        wei = int(p.get('wei'))
        if wei != int(total) * cw: skipped.append('wei'); continue
        try:
            tx = pay(p['to'], wei, p.get('data', '0x'), role='shop')
        except Exception as e:
            rec['stopped'] = {'quote': quote, 'error': str(e)[:200]}; save(rec)
            return {'status': 'stopped', 'detail': rec['stopped']}
        rr = None
        for _ in range(3):
            rr = H.post(kit.market + '/api/supply', headers=h, json={'quote': quote, 'tx_hash': tx}, timeout=120)
            if rr.status_code != 503: break
            time.sleep(3)
        if rr is None or rr.status_code != 200:
            rec['stopped'] = {'quote': quote, 'tx': tx, 'status': getattr(rr, 'status_code', None)}; save(rec)
            return {'status': 'stopped', 'detail': rec['stopped']}
        rec['bought'] = {'unit': u.get('unit') or u.get('id'), 'cost': cost, 'grade': g, 'total': total, 'tx': tx, 'at': int(now)}
        save(rec)
        return {'status': 'bought', 'bought': rec['bought'], 'skipped': skipped, 'times': len(rec.get('history') or []) + 1}
    rec.setdefault('tries', []).append({'at': int(now), 'skipped': skipped[-6:]})
    rec['tries'] = rec['tries'][-20:]; save(rec)
    return {'status': 'not_bought', 'skipped': skipped}
