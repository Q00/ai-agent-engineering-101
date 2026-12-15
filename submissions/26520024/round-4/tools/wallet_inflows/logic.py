import json, base64, httpx

TOPIC = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
HINTS = ('faucet', 'market', 'treasury', 'clearing', 'bank', 'escrow', 'fee', 'wholesale', 'supply', 'mint')
WINDOW = 43200
MAX_BLOCKS = 3000
BATCH = 100
LOG_CHUNK = 5000


def http_get(url, headers=None):
    r = httpx.get(url, headers=headers or {}, timeout=10)
    if r.status_code != 200:
        raise RuntimeError('GET %s -> %s' % (url, r.status_code))
    return r.json()


def rpc_batch(url, calls):
    body = [{'jsonrpc': '2.0', 'id': i, 'method': m, 'params': p} for i, (m, p) in enumerate(calls)]
    r = httpx.post(url, json=body, timeout=20)
    if r.status_code != 200:
        raise RuntimeError('rpc http %s' % r.status_code)
    data = r.json()
    if isinstance(data, dict):
        data = [data]
    by = {d.get('id'): d for d in data if isinstance(d, dict)}
    return [by.get(i) for i in range(len(calls))]


def load_json(name):
    try:
        with open(name, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def _rpc(url, calls, errors, label):
    try:
        res = rpc_batch(url, calls)
    except Exception as e:
        errors.append('rpc %s: %s' % (label, str(e)[:160]))
        return [None] * len(calls)
    out = []
    for i, el in enumerate(res):
        if not isinstance(el, dict) or el.get('error') is not None or el.get('result') is None:
            err = el.get('error') if isinstance(el, dict) else 'no element'
            errors.append('rpc %s %s%s: %s' % (label, calls[i][0], json.dumps(calls[i][1])[:60], str(err)[:120]))
            out.append(None)
        else:
            out.append(el['result'])
    return out


def _hx(v):
    try:
        return int(v, 16) if isinstance(v, str) else int(v or 0)
    except Exception:
        return 0


def _is_addr(v):
    return isinstance(v, str) and v.startswith('0x') and len(v) == 42


def _walk(o, path, out):
    if isinstance(o, dict):
        for k, v in o.items():
            _walk(v, path + [str(k)], out)
    elif isinstance(o, list):
        for v in o:
            _walk(v, path, out)
    elif _is_addr(o):
        out.append(('.'.join(path), o.lower()))


def _chain_facts(chain):
    rpc = None
    cw = None
    for src in (chain, chain.get('chain') if isinstance(chain.get('chain'), dict) else {}, chain.get('maroo') if isinstance(chain.get('maroo'), dict) else {}):
        for k in ('rpc_url', 'rpc', 'rpcUrl', 'url'):
            if not rpc and isinstance(src.get(k), str) and src.get(k).startswith('http'):
                rpc = src.get(k)
        if cw is None and src.get('credit_wei') is not None:
            try:
                cw = int(src.get('credit_wei'))
            except Exception:
                pass
    pairs = []
    _walk(chain, [], pairs)
    addrs, keys = set(), []
    for k, a in pairs:
        if any(h in k.lower() for h in HINTS):
            addrs.add(a)
            keys.append(k)
    return rpc, cw, addrs, keys


def _entries(body):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ('entries', 'ledger', 'items', 'data'):
            if isinstance(body.get(k), list):
                return body[k]
    return []


def _our_settles(body, name, wallet):
    txs, amounts = set(), set()
    for e in _entries(body):
        if not isinstance(e, dict) or e.get('kind') != 'settle':
            continue
        d = e.get('data') if isinstance(e.get('data'), dict) else {}
        g = lambda k: d.get(k) if d.get(k) is not None else e.get(k)
        seller = str(g('seller') or '').lower()
        if g('shop') != name and seller != wallet:
            continue
        for k in ('tx', 'tx_hash', 'txHash'):
            if isinstance(g(k), str):
                txs.add(g(k).lower())
        try:
            a = int(g('amount'))
            amounts.add(a)
            amounts.add(a - a // 100 - 210)
        except Exception:
            pass
    return txs, amounts


def _jwt_payload(t):
    try:
        p = t.split('.')[1]
        return json.loads(base64.urlsafe_b64decode(p + '=' * (-len(p) % 4)))
    except Exception:
        return {}


def _checkouts():
    out = []
    for fn in ('checkouts.json', 'reservations.json'):
        data = load_json(fn)
        items = []
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            for k, v in data.items():
                if isinstance(v, dict):
                    v = dict(v)
                    v.setdefault('_key', k)
                    items.append(v)
                elif isinstance(v, list):
                    items.extend(v)
        for it in items:
            if not isinstance(it, dict):
                continue
            p = dict(it.get('payload') or {}) if isinstance(it.get('payload'), dict) else {}
            for jk in ('checkout_jwt', 'jwt'):
                if isinstance(it.get(jk), str):
                    p.update(_jwt_payload(it[jk]))
            m = dict(p)
            m.update({k: v for k, v in it.items() if v is not None})
            try:
                price = int(m.get('price'))
            except Exception:
                continue
            cid = m.get('checkout_id') or m.get('id') or m.get('order_id') or m.get('task') or m.get('_key')
            out.append({'file': fn, 'id': cid, 'price': price, 'unit': m.get('unit'), 'sku': m.get('item') or m.get('sku')})
    return out


def _scan(kit):
    errors = []
    res = {'ok': False, 'count': 0, 'unsettled_count': 0, 'market_count': 0, 'other_count': 0, 'settled_count': 0,
           'blocks_scanned': 0, 'window_covered_s': 0, 'truncated': False, 'market_keys': [], 'inflows': [], 'errors': errors}
    wallet = str(kit.address('shop') or '').lower()
    try:
        chain = http_get(kit.market + '/api/chain')
    except Exception as e:
        errors.append('chain: %s' % str(e)[:160])
        chain = None
    if not isinstance(chain, dict):
        errors.append('no blocks scanned')
        return res
    rpc, cw, maddrs, mkeys = _chain_facts(chain)
    res['market_keys'] = mkeys[:15]
    if not cw:
        errors.append('chain: credit_wei missing')
    if not rpc:
        errors.append('chain: rpc url missing')
        errors.append('no blocks scanned')
        return res
    try:
        stxs, samounts = _our_settles(http_get(kit.market + '/api/ledger?after=-3000'), kit.name, wallet)
    except Exception as e:
        errors.append('ledger: %s' % str(e)[:160])
        stxs, samounts = set(), set()
    head_r = _rpc(rpc, [('eth_blockNumber', [])], errors, 'head')[0]
    inflows = []
    if head_r is not None:
        head = _hx(head_r)
        sample = max(0, head - 200)
        hb = _rpc(rpc, [('eth_getBlockByNumber', [hex(head), False]), ('eth_getBlockByNumber', [hex(sample), False])], errors, 'sample')
        bt = 2.0
        if hb[0] and hb[1] and head > sample:
            bt = max(0.1, (_hx(hb[0].get('timestamp')) - _hx(hb[1].get('timestamp'))) / float(head - sample))
        need = int(WINDOW / bt) + 1
        nfull = min(need, MAX_BLOCKS, head + 1)
        res['truncated'] = need > MAX_BLOCKS and head + 1 > MAX_BLOCKS
        ts_head, ts_min = None, None
        b = head
        while b > head - nfull:
            lo = max(head - nfull + 1, b - BATCH + 1)
            calls = [('eth_getBlockByNumber', [hex(n), True]) for n in range(b, lo - 1, -1)]
            for blk in _rpc(rpc, calls, errors, 'blocks'):
                if not isinstance(blk, dict):
                    continue
                res['blocks_scanned'] += 1
                ts = _hx(blk.get('timestamp'))
                ts_head = ts if ts_head is None else max(ts_head, ts)
                ts_min = ts if ts_min is None else min(ts_min, ts)
                for tx in blk.get('transactions') or []:
                    if isinstance(tx, dict) and str(tx.get('to') or '').lower() == wallet and _hx(tx.get('value')) > 0:
                        inflows.append({'kind': 'native', 'tx': str(tx.get('hash') or '').lower(), 'from': str(tx.get('from') or '').lower(), 'wei': _hx(tx.get('value')), 'block': _hx(blk.get('number')), 'ts': ts})
            b = lo - 1
        if ts_head is not None:
            res['window_covered_s'] = ts_head - ts_min
        padded = '0x' + '0' * 24 + wallet[2:]
        lstart = max(0, head - min(need, 200000) + 1)
        calls = []
        s = lstart
        while s <= head:
            e = min(head, s + LOG_CHUNK - 1)
            calls.append(('eth_getLogs', [{'fromBlock': hex(s), 'toBlock': hex(e), 'topics': [TOPIC, None, padded]}]))
            s = e + 1
        for i in range(0, len(calls), 20):
            for logs in _rpc(rpc, calls[i:i + 20], errors, 'logs'):
                for lg in logs or []:
                    t = lg.get('topics') or []
                    if len(t) < 3:
                        continue
                    inflows.append({'kind': 'erc20', 'token': str(lg.get('address') or '').lower(), 'tx': str(lg.get('transactionHash') or '').lower(), 'from': '0x' + str(t[1])[-40:].lower(), 'wei': _hx(lg.get('data')), 'block': _hx(lg.get('blockNumber'))})
    cos = _checkouts()
    for f in inflows:
        f['credits'] = f['wei'] // cw if cw else None
        c = f['credits']
        if f['tx'] in stxs:
            f['label'], f['why'] = 'settled', 'tx in settle'
        elif c is not None and c in samounts:
            f['label'], f['why'] = 'settled', 'amount matches our settle'
        elif f['from'] in maddrs:
            f['label'] = 'market'
        elif not c:
            f['label'] = 'other'
        else:
            f['label'] = 'unsettled'
            m = [x for x in cos if x['price'] == c][:3]
            if m:
                f['possible_payment_for'] = m
    order = {'unsettled': 0, 'other': 1, 'market': 2, 'settled': 3}
    inflows.sort(key=lambda x: (order[x['label']], -x.get('block', 0)))
    for k in ('unsettled', 'market', 'other', 'settled'):
        res[k + '_count'] = sum(1 for x in inflows if x['label'] == k)
    res['count'] = len(inflows)
    res['inflows'] = inflows[:25]
    if res['blocks_scanned'] == 0:
        errors.append('no blocks scanned')
    res['errors'] = errors[:12]
    res['ok'] = not errors
    return res


def run(args, kit):
    try:
        return _scan(kit)
    except Exception as e:
        return {'ok': False, 'count': 0, 'blocks_scanned': 0, 'inflows': [], 'errors': ['crash: %s' % str(e)[:200], 'no blocks scanned']}
