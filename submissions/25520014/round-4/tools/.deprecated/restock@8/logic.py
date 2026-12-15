import httpx, json, time

LIM = {'balance_floor': 2500000, 'grain_stock_max': 600000, 'day_buy_max': 400000, 'window_buy_max': 150000}
LOG = 'restock_log.jsonl'
UNIT_CAP = {'G0467ce40': 10000}
TRIAL_UNIT_CAP = 10000


def rd(path):
    try:
        return [json.loads(x) for x in open(path, encoding='utf-8') if x.strip()]
    except Exception:
        return []


def run(args, kit):
    dry = bool(args.get('dry_run'))
    mock = args.get('mock')
    now = time.time()
    lim = dict(LIM)
    try:
        lim.update(json.load(open('limits.json', encoding='utf-8')))
    except Exception:
        pass
    H = {'authorization': 'Bearer ' + kit.token('shop')}
    if mock:
        win, log, cw, bal = mock['window'], list(mock.get('log', [])), mock.get('credit_wei', 1), mock['balance']
    else:
        win = httpx.get(kit.market + '/api/restock', timeout=15).json()
        log = rd(LOG)
        ch = httpx.get(kit.market + '/api/chain', timeout=15).json()
        cw = int(ch['credit_wei'])
        rp = httpx.post(ch['rpc'], json={'jsonrpc': '2.0', 'id': 1, 'method': 'eth_getBalance', 'params': [kit.address('shop'), 'latest']}, timeout=15).json()
        bal = int(rp['result'], 16) // cw
    if not (win.get('opens_at', 0) <= now <= win.get('closes_at', 0)):
        return {'window': win, 'bought': [], 'note': '창 닫힘'}
    items = args.get('items') or [{'sku': 'G08f8a849', 'qty': 3}]
    day = int((now + 32400) // 86400)
    spent_day = sum(r.get('credits', 0) for r in log if r.get('status') == 'done' and int((r.get('ts', 0) + 32400) // 86400) == day)
    spent_win = sum(r.get('credits', 0) for r in log if r.get('status') == 'done' and r.get('ts', 0) >= win.get('opens_at', 0))
    stock = args.get('stock_cost', 0)
    out, writes = [], []

    def put(rec):
        rec['ts'] = now
        writes.append(rec)
        log.append(rec)
        if not dry:
            open(LOG, 'a', encoding='utf-8').write(json.dumps(rec, ensure_ascii=False) + '\n')

    def confirm(q, tx):
        if mock or dry:
            return {'ok': True}
        r = httpx.post(kit.market + '/api/supply', json={'quote': q, 'tx_hash': tx}, headers=H, timeout=60)
        return {'ok': r.status_code < 300, 'status': r.status_code}

    for it in items:
        sku, qty = it['sku'], int(it.get('qty', 1))
        recs = [r for r in log if r.get('sku') == sku]
        last = recs[-1] if recs else None
        if last and last['status'] == 'paying':
            out.append({'sku': sku, 'action': 'skip_paying'})
            continue
        if last and last['status'] == 'paid':
            c = confirm(last['quote'], last['tx_hash'])
            if c['ok']:
                d = {k: last.get(k) for k in ('sku', 'quote', 'wei', 'tx_hash', 'credits', 'goods_total', 'storage', 'qty')}
                d['status'] = 'done'
                put(d)
            out.append({'sku': sku, 'action': 'confirm_retry', 'ok': c['ok']})
            continue
        if it.get('trial') and any(r['status'] == 'done' for r in recs) and sku not in args.get('sold', []):
            out.append({'sku': sku, 'action': 'skip_trial_unsold'})
            continue
        if mock:
            q = mock['quote']
        else:
            r = httpx.post(kit.market + '/api/supply', json={'sku': sku, 'qty': qty}, headers=H, timeout=30)
            if r.status_code == 429:
                out.append({'sku': sku, 'action': 'rate_limited'})
                break
            if r.status_code != 402:
                out.append({'sku': sku, 'action': 'no_quote', 'status': r.status_code})
                continue
            q = r.json()
        wei = int(q['pay']['wei'])
        cost = -(-wei // cw)
        storage = int(q.get('storage', 0) or 0)
        goods = int(q.get('goods', cost - storage) or 0)
        unit = round(goods / max(qty, 1))
        cap = UNIT_CAP.get(sku, TRIAL_UNIT_CAP if it.get('trial') else None)
        if cap is not None and unit > cap:
            out.append({'sku': sku, 'action': 'reject_unit_cap', 'unit_cost': unit, 'cap': cap})
            continue
        if bal - cost < lim['balance_floor'] or spent_day + cost > lim['day_buy_max'] or spent_win + cost > lim['window_buy_max'] or stock + goods > lim['grain_stock_max']:
            out.append({'sku': sku, 'action': 'reject_limit', 'cost': cost, 'goods_total': goods, 'storage': storage})
            continue
        qid = q.get('quote')
        base = {'sku': sku, 'qty': qty, 'quote': qid, 'wei': wei, 'credits': cost, 'goods_total': goods, 'storage': storage}
        put(dict(base, status='paying'))
        tx = '0x' + '0' * 64 if dry else kit.pay(q['pay']['to'], wei, q['pay'].get('data', '0x'), 'shop')
        put(dict(base, tx_hash=tx, status='paid'))
        c = confirm(qid, tx)
        if c['ok']:
            put(dict(base, tx_hash=tx, status='done'))
            bal -= cost
            spent_day += cost
            spent_win += cost
            stock += goods
        out.append({'sku': sku, 'action': 'bought' if c['ok'] else 'paid_unconfirmed', 'cost': cost, 'goods_total': goods, 'storage': storage, 'unit_cost': unit})
        if not dry and not mock:
            time.sleep(10)
    return {'bought': out, 'writes': writes if dry else len(writes)}
