import httpx, json, time

# trial_goods v3 (owner 2026-12-02): keep a few general goods in stock and buy again when they sell.
# v2: the mattress, one at a time. v3 ("손님 에이전트가 많이 찾는 물건이라면 시험해줘"): the village customers' most
# frequent need is laundry detergent (41 of 181 customers in town, 12-02), which the market's catalog does not carry;
# the nearest is a percarbonate laundry bleach. Kleenex sells 60+ a day across the market.
# v4 (owner: data, not similarity): the bleach is out. Round 4 has one bleach sale in total, 2 units sat 3.5 days at the
# busiest shop, and 58 customers thinking of detergent bought food only (0 bleach). Kleenex: 63 public sales in 24 h.
# v5 (owner 2026-12-03): the mattress is bought at grade A only. Defect chance A 3% / B 12% (customer code): the 72 h
# warranty refund is expected at ~8,600 per sale at A and ~34,300 at B, more than B's ~17,000 lower cost.
A_ONLY = ('G0667d440',)
# v6 (owner 2026-12-09, Round 4 ends 12-14 23:59 KST): stop buying before the end. Stock left at the end is money spent.
# Mattress: 0.3 sold a day, cost ~191k plus 23k/day storage, so no new mattress from 12-09 10:00 (the one in stock still sells).
# Kleenex: ~5.7 a day, sells within a day, so it is bought until 12-14 00:00. Nothing at all after 12-14 18:00.
STOP_AT = {'G0667d440': 1796778000, 'Ge7c7a1f6': 1797174000}   # 12-09 10:00, 12-14 00:00 KST
ALL_STOP = 1797238800                                           # 12-14 18:00 KST
SPEC = [  # sku, short name, max unit cost, keep in stock, buys per 24 h
    ('G0667d440', '지누스 스프링 매트리스 20cm', 240000, 1, 2),
    ('Ge7c7a1f6', '크리넥스 3겹 24롤', 16500, 2, 6),
]
CALL_CAP = 250000          # all payments in one call
REC = 'trial_goods.json'

def _load(p, d):
    try:
        with open(p, encoding='utf-8') as f: return json.load(f)
    except Exception: return d

def _save(p, o):
    with open(p, 'w', encoding='utf-8') as f: json.dump(o, f, ensure_ascii=False, indent=1)

def _migrate(rec):
    """v1/v2 kept only the mattress at the top level."""
    if 'bought' in rec or 'history' in rec:
        old = [b for b in (rec.get('history') or []) + ([rec['bought']] if rec.get('bought') else []) if isinstance(b, dict)]
        buys = list({(b.get('unit'), b.get('at')): b for b in old}.values())
        rec = {'stopped': rec.get('stopped'), 'G0667d440': {'buys': buys}}
    return rec

def run(args, kit):
    t = bool(getattr(kit, 'testing', False))
    H = args['test_http'] if t and 'test_http' in args else httpx
    pay = args['test_pay'] if t and 'test_pay' in args else kit.pay
    now = float(args.get('test_now', time.time())) if t else time.time()
    rec = _migrate(json.loads(json.dumps(args.get('test_rec') or {})) if t else _load(REC, {}))
    def save(o):
        if t: args['test_saved'] = o
        else: _save(REC, o)
    if rec.get('stopped'): return {'status': 'stopped', 'detail': rec['stopped']}
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    r = H.get(kit.market + '/api/inventory', headers=h, timeout=20)
    j = r.json() if r.status_code == 200 else None
    if not isinstance(j, dict) or not isinstance(j.get('units'), list) or not j['units']:
        return {'status': 'inventory_unreadable', 'http': r.status_code}
    have = {}
    for u in j['units']: have[u.get('sku')] = have.get(u.get('sku'), 0) + 1
    todo, out = [], {}
    for sku, name, maxc, keep, cap in SPEC:
        if now >= min(STOP_AT.get(sku, ALL_STOP), ALL_STOP): out[sku] = 'round_end_stop'; continue
        day = [b for b in rec.get(sku, {}).get('buys', []) if now - float(b.get('at') or 0) < 86400]
        room = min(keep - have.get(sku, 0), cap - len(day))
        if have.get(sku, 0) >= keep: out[sku] = 'in_stock'
        elif room <= 0: out[sku] = 'day_cap'
        else: todo.append((sku, name, maxc, room))
    if not todo: return {'status': 'nothing_to_buy', 'items': out, 'round_end': 'mattress stopped 12-09 10:00, kleenex 12-14 00:00, all 12-14 18:00 KST'}
    rs = H.get(kit.market + '/api/restock', headers=h, timeout=20).json()
    if not rs.get('open'): return {'status': 'closed', 'opens_at': rs.get('opens_at'), 'items': out}
    closes = float(rs['closes_at']); spent = 0.0
    for sku, name, maxc, room in todo:
        got, skipped = 0, []
        for _ in range(room + 2):
            if got >= room: break
            if time.time() >= closes - 30: skipped.append('window_closing'); break
            r = H.post(kit.market + '/api/supply', headers=h, json={'sku': sku, 'qty': 1}, timeout=30)
            if r.status_code == 429:
                time.sleep(float(r.json().get('wait', 10)) + 0.5)
                continue
            if r.status_code != 402: skipped.append('status %s' % r.status_code); continue
            q = r.json(); quote = q.get('quote'); units = q.get('units') or []; p = q.get('pay') or {}
            try: total = float(q.get('total'))
            except Exception: skipped.append('total'); continue
            if not isinstance(quote, str) or len(units) != 1 or not isinstance(units[0], dict): skipped.append('quote_or_units'); continue
            u = units[0]; g = str(u.get('grade'))
            if u.get('kind') != 'goods' or u.get('sku', sku) != sku: skipped.append('not_the_sku'); continue
            if g not in ('A', 'B'): skipped.append('grade_' + g); continue
            if sku in A_ONLY and g != 'A': skipped.append('grade_' + g + '_A_only'); continue
            try: cost = float(u['cost'])
            except Exception: skipped.append('cost'); continue
            if cost > maxc: skipped.append('cost %d' % cost); continue
            if spent + total > CALL_CAP: skipped.append('call_cap'); break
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
                rec['stopped'] = {'sku': sku, 'quote': quote, 'error': str(e)[:200]}; save(rec)
                return {'status': 'stopped', 'detail': rec['stopped']}
            rr = None
            for _ in range(3):
                rr = H.post(kit.market + '/api/supply', headers=h, json={'quote': quote, 'tx_hash': tx}, timeout=120)
                if rr.status_code != 503: break
                time.sleep(3)
            if rr is None or rr.status_code != 200:
                rec['stopped'] = {'sku': sku, 'quote': quote, 'tx': tx, 'status': getattr(rr, 'status_code', None)}; save(rec)
                return {'status': 'stopped', 'detail': rec['stopped']}
            b = {'unit': u.get('unit') or u.get('id'), 'cost': cost, 'grade': g, 'total': total, 'tx': tx, 'at': int(now)}
            s = rec.setdefault(sku, {}); s['buys'] = (s.get('buys') or [])[-29:] + [b]
            spent += total; got += 1
            save(rec)
        out[sku] = {'name': name, 'bought': got, 'skipped': skipped[-5:]}
    save(rec)
    return {'status': 'done', 'spent': spent, 'items': out}
