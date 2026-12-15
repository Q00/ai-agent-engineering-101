import json, time, base64, os, re
import httpx

WINDOW_S = 43200
NATIVE_BUDGET_S = 60.0
MAX_NATIVE_BLOCKS = 4000
LOG_CHUNK = 5000
TRANSFER_TOPIC = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
ADDR_RE = re.compile(r'^0x[0-9a-fA-F]{40}$')


def http_get(url, params=None, token=None):
    h = {'authorization': 'Bearer ' + token} if token else {}
    r = httpx.get(url, params=params, headers=h, timeout=15)
    try:
        body = r.json()
    except Exception:
        body = None
    return r.status_code, body


def rpc_call(rpc_url, method, params):
    r = httpx.post(rpc_url, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, timeout=15)
    j = r.json()
    if 'error' in j:
        raise RuntimeError(str(j['error'])[:200])
    return j.get('result')


def get_our_address(kit):
    return kit.address('shop')


def get_token(kit):
    try:
        return kit.token('shop')
    except Exception:
        return None


def _b64json(part):
    try:
        part += '=' * (-len(part) % 4)
        return json.loads(base64.urlsafe_b64decode(part.encode()).decode('utf-8'))
    except Exception:
        return None


def _walk_jwts(obj, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str) and v.count('.') == 2 and len(v) > 40:
                p = _b64json(v.split('.')[1])
                if isinstance(p, dict):
                    out.append(p)
            else:
                _walk_jwts(v, out)
        if 'price' in obj and ('unit' in obj or 'item' in obj):
            out.append(obj)
    elif isinstance(obj, list):
        for v in obj:
            _walk_jwts(v, out)


def load_checkouts():
    out = []
    for fn in ('checkouts.json', 'reservations.json', 'offers_log.json'):
        try:
            with open(fn, encoding='utf-8') as f:
                _walk_jwts(json.load(f), out)
        except Exception:
            pass
    res, seen = [], set()
    for p in out:
        try:
            price = int(p.get('price'))
        except Exception:
            continue
        key = (p.get('task') or p.get('id'), p.get('unit'), price)
        if key in seen:
            continue
        seen.add(key)
        res.append({'id': p.get('task') or p.get('id') or p.get('checkout_id'), 'unit': p.get('unit'), 'sku': p.get('item') or p.get('sku'), 'price': price})
    return res


def _hx(v):
    try:
        return int(v, 16) if isinstance(v, str) else int(v or 0)
    except Exception:
        return 0


def _collect_addrs(obj, out, keyhint=''):
    if isinstance(obj, dict):
        for k, v in obj.items():
            _collect_addrs(v, out, (keyhint + '.' + str(k)).lower())
    elif isinstance(obj, list):
        for v in obj:
            _collect_addrs(v, out, keyhint)
    elif isinstance(obj, str) and ADDR_RE.match(obj):
        if any(w in keyhint for w in ('faucet', 'market', 'clearing', 'treasury', 'bank', 'wholesale', 'house', 'escrow', 'minter')):
            out.add(obj.lower())


def _net(amount):
    return amount - amount // 100 - 210


def run(args, kit):
    errors = []
    base = (kit.market or '').rstrip('/')
    try:
        our = (get_our_address(kit) or '').lower()
    except Exception as e:
        return {'ok': False, 'error': 'no shop address: %s' % e, 'count': 0, 'inflows': [], 'errors': []}
    try:
        st, chain = http_get(base + '/api/chain')
    except Exception as e:
        return {'ok': False, 'error': 'chain: %s' % str(e)[:200], 'count': 0, 'inflows': [], 'errors': []}
    if st != 200 or not isinstance(chain, dict):
        return {'ok': False, 'error': 'chain status %s' % st, 'count': 0, 'inflows': [], 'errors': []}
    src = [chain] + [chain[k] for k in ('chain', 'maroo') if isinstance(chain.get(k), dict)]
    rpc = cw = None
    token_addr = None
    for s in src:
        for k in ('rpc_url', 'rpc', 'rpcUrl', 'url'):
            if not rpc and isinstance(s.get(k), str) and s[k].startswith('http'):
                rpc = s[k]
        if cw is None and s.get('credit_wei') is not None:
            try:
                cw = int(s['credit_wei'])
            except Exception:
                pass
        for k in ('token', 'token_address', 'tokrw', 'erc20', 'contract'):
            v = s.get(k)
            if isinstance(v, dict):
                v = v.get('address')
            if not token_addr and isinstance(v, str) and ADDR_RE.match(v):
                token_addr = v.lower()
    if not rpc:
        return {'ok': False, 'error': 'no rpc url in /api/chain', 'count': 0, 'inflows': [], 'errors': []}
    if not cw or cw <= 0:
        errors.append('credit_wei missing; using 10**18')
        cw = 10 ** 18
    market_addrs = set()
    _collect_addrs(chain, market_addrs)
    market_addrs.discard(our)

    # ledger
    settles, ledger_addrs, settle_tx = [], set(), {}
    try:
        st, led = http_get(base + '/api/ledger', {'after': -3000})
        entries = led.get('entries') if isinstance(led, dict) else led
        if not isinstance(entries, list):
            entries = (led or {}).get('items') or (led or {}).get('ledger') or [] if isinstance(led, dict) else []
        if st != 200:
            errors.append('ledger status %s' % st)
        for e in entries or []:
            if not isinstance(e, dict):
                continue
            d = e.get('data') if isinstance(e.get('data'), dict) else {}
            blob = json.dumps(e, ensure_ascii=False).lower()
            for a in re.findall(r'0x[0-9a-f]{40}', blob):
                if a != our:
                    ledger_addrs.add(a)
            if e.get('kind') == 'settle':
                shop = d.get('shop') or e.get('shop')
                seller = str(d.get('seller') or d.get('shop_wallet') or '').lower()
                if shop == kit.name or (our and seller == our):
                    try:
                        amt = int(d.get('amount') or e.get('amount') or 0)
                    except Exception:
                        amt = 0
                    s = {'seq': e.get('seq'), 'amount': amt, 'unit': d.get('unit')}
                    settles.append(s)
                    for k in ('tx', 'tx_hash', 'payment_tx', 'paid_tx'):
                        t = d.get(k) or e.get(k)
                        if isinstance(t, str):
                            settle_tx[t.lower()] = s
    except Exception as e:
        errors.append('ledger: %s' % str(e)[:150])
    try:
        checkouts = load_checkouts() or []
    except Exception as e:
        checkouts = []
        errors.append('checkouts: %s' % str(e)[:150])

    # blocks
    raw, blocks_scanned, truncated, covered = [], 0, False, 0
    try:
        latest = _hx(rpc_call(rpc, 'eth_blockNumber', []))
        top = rpc_call(rpc, 'eth_getBlockByNumber', [hex(latest), True]) or {}
        top_ts = _hx(top.get('timestamp'))
        probe = max(0, latest - 100)
        bt = 2.0
        if probe < latest:
            pb = rpc_call(rpc, 'eth_getBlockByNumber', [hex(probe), False]) or {}
            dt = top_ts - _hx(pb.get('timestamp'))
            if dt > 0:
                bt = dt / float(latest - probe)
        start = max(0, latest - int(WINDOW_S / max(bt, 0.1)))
        cutoff = top_ts - WINDOW_S
        t0 = time.monotonic()
        oldest_ts = top_ts
        b = latest
        blk = top
        while b >= start:
            if b != latest:
                if time.monotonic() - t0 > NATIVE_BUDGET_S or blocks_scanned >= MAX_NATIVE_BLOCKS:
                    truncated = True
                    break
                blk = rpc_call(rpc, 'eth_getBlockByNumber', [hex(b), True]) or {}
            ts = _hx(blk.get('timestamp'))
            if ts and ts < cutoff:
                break
            blocks_scanned += 1
            oldest_ts = ts or oldest_ts
            for tx in blk.get('transactions') or []:
                if isinstance(tx, dict) and str(tx.get('to') or '').lower() == our and _hx(tx.get('value')) > 0:
                    raw.append({'tx_hash': tx.get('hash'), 'from': str(tx.get('from') or '').lower(), 'value_wei': _hx(tx.get('value')), 'block': b, 'ts': ts, 'kind_src': 'native'})
            b -= 1
        covered = max(0, top_ts - oldest_ts)
        topic_to = '0x' + '0' * 24 + our[2:]
        lo = start
        while lo <= latest:
            hi = min(latest, lo + LOG_CHUNK - 1)
            flt = {'fromBlock': hex(lo), 'toBlock': hex(hi), 'topics': [TRANSFER_TOPIC, None, topic_to]}
            if token_addr:
                flt['address'] = token_addr
            try:
                for lg in rpc_call(rpc, 'eth_getLogs', [flt]) or []:
                    tp = lg.get('topics') or []
                    if len(tp) < 3:
                        continue
                    raw.append({'tx_hash': lg.get('transactionHash'), 'from': '0x' + tp[1][-40:].lower(), 'value_wei': _hx(lg.get('data')), 'block': _hx(lg.get('blockNumber')), 'ts': None, 'kind_src': 'erc20'})
            except Exception as e:
                errors.append('logs %d-%d: %s' % (lo, hi, str(e)[:100]))
            lo = hi + 1
    except Exception as e:
        errors.append('rpc: %s' % str(e)[:200])

    inflows, seen = [], set()
    used_seq = set()
    for r in raw:
        key = (str(r['tx_hash']).lower(), r['kind_src'])
        if key in seen:
            continue
        seen.add(key)
        credits = r['value_wei'] // cw
        item = {'tx_hash': r['tx_hash'], 'from': r['from'], 'value_wei': str(r['value_wei']), 'credits': credits, 'block': r['block'], 'ts': r['ts'], 'kind': 'other', 'settled': False, 'seq': None, 'possible_payment_for': None}
        s = settle_tx.get(str(r['tx_hash']).lower())
        if not s:
            for c in settles:
                if c['seq'] not in used_seq and credits in (c['amount'], _net(c['amount'])) and c['amount'] > 0:
                    s = c
                    break
        if s:
            used_seq.add(s['seq'])
            item.update(kind='settled', settled=True, seq=s['seq'])
        elif r['from'] in market_addrs:
            item['kind'] = 'market'
        else:
            m = [c for c in checkouts if credits in (c['price'], _net(c['price']))]
            if m:
                item['possible_payment_for'] = [{'id': c.get('id'), 'unit': c.get('unit'), 'sku': c.get('sku'), 'price': c['price']} for c in m[:3]]
                item['kind'] = 'unsettled'
            elif r['from'] in ledger_addrs:
                item['kind'] = 'unsettled'
        inflows.append(item)
    order = {'unsettled': 0, 'other': 1, 'market': 2, 'settled': 3}
    inflows.sort(key=lambda x: (order[x['kind']], -(x['block'] or 0)))
    cnt = lambda k: sum(1 for x in inflows if x['kind'] == k)
    return {'ok': True, 'count': len(inflows), 'unsettled_count': cnt('unsettled'), 'market_count': cnt('market'), 'other_count': cnt('other'), 'settled_count': cnt('settled'), 'blocks_scanned': blocks_scanned, 'window_covered_s': covered, 'truncated': truncated, 'inflows': inflows[:25], 'errors': errors[:5]}
