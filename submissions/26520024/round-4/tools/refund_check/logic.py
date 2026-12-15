import json, os, email.utils
import httpx

DONE = 'refunds_done.json'
REC_FILES = ['reservations.json', 'checkouts.json', 'offers_log.json', 'offers.json']
MIN_AGE = 300
WINDOW = 1500
PAY_CAP = 20000
EXTRA_OK = 2


def _get(url, params=None):
    r = httpx.get(url, params=params, timeout=8)
    if r.status_code != 200:
        raise RuntimeError('HTTP %s %s: %s' % (r.status_code, url, r.text[:200]))
    return r


def load_done():
    try:
        with open(DONE, encoding='utf-8') as f:
            d = json.load(f)
    except FileNotFoundError:
        d = {}
    except Exception:
        d = {}
    if not isinstance(d, dict):
        d = {}
    d.setdefault('orders', {})
    d.setdefault('txs', {})
    return d


def save_done(d):
    with open(DONE, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


def _norm(rec, key_hint=None):
    c = rec.get('checkout') if isinstance(rec.get('checkout'), dict) else rec
    cid = c.get('id') or rec.get('checkout_id') or c.get('checkout_id')
    if not (isinstance(cid, str) and cid.startswith('co-')):
        if isinstance(key_hint, str) and key_hint.startswith('co-'):
            cid = key_hint
        else:
            return None
    unit = c.get('unit') or rec.get('unit') or (key_hint if isinstance(key_hint, str) and key_hint.startswith('u-') else None)
    sku = c.get('item') or c.get('sku') or rec.get('sku') or rec.get('item')
    price = c.get('price', rec.get('price'))
    iat = c.get('iat', rec.get('iat'))
    return {'id': cid, 'unit': unit, 'sku': sku, 'price': price, 'iat': iat}


def _walk(obj, out, key_hint=None):
    if isinstance(obj, dict):
        n = _norm(obj, key_hint)
        if n:
            old = out.get(n['id'])
            score = sum(1 for v in n.values() if v is not None)
            if not old or score >= sum(1 for v in old.values() if v is not None):
                out[n['id']] = n
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                _walk(v, out, k)
    elif isinstance(obj, list):
        for v in obj:
            _walk(v, out, None)


def load_checkouts():
    out = {}
    for fn in REC_FILES:
        try:
            with open(fn, encoding='utf-8') as f:
                _walk(json.load(f), out)
        except Exception:
            continue
    return out


def fetch_ledger(kit):
    r = _get(kit.market.rstrip('/') + '/api/ledger', {'after': -WINDOW})
    body = r.json()
    if isinstance(body, dict) and body.get('now') is None:
        try:
            rr = _get(kit.market.rstrip('/') + '/api/restock')
            body['now'] = rr.json().get('now')
        except Exception:
            pass
        if body.get('now') is None:
            dh = r.headers.get('date')
            if dh:
                try:
                    body['now'] = email.utils.parsedate_to_datetime(dh).timestamp()
                except Exception:
                    pass
    return body


def fetch_chain(kit):
    return _get(kit.market.rstrip('/') + '/api/chain').json()


def rpc_call(url, method, params):
    r = httpx.post(url, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, timeout=10)
    if r.status_code != 200:
        raise RuntimeError('RPC HTTP %s' % r.status_code)
    j = r.json()
    if j.get('error'):
        raise RuntimeError('RPC error %s' % j['error'])
    return j.get('result')


def _find(d, pred):
    if isinstance(d, dict):
        for k, v in d.items():
            if pred(k, v):
                return v
        for v in d.values():
            x = _find(v, pred)
            if x is not None:
                return x
    return None


def _entries(body):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ('entries', 'ledger', 'items', 'events', 'data'):
            if isinstance(body.get(k), list):
                return body[k]
    return []


def _kind(e):
    for k in ('kind', 'type', 'event', 'op'):
        v = e.get(k)
        if isinstance(v, str):
            return v.lower()
    return ''


def _ts(e):
    for k in ('ts', 'at', 'time', 'timestamp', 'created_at'):
        v = e.get(k)
        if isinstance(v, (int, float)):
            return float(v)
    return None


def _hex(v):
    try:
        return int(v, 16) if isinstance(v, str) else int(v)
    except Exception:
        return None


def run(args, kit):
    try:
        return _run(args or {}, kit)
    except Exception as e:
        return {'ok': False, 'error': '%s: %s' % (type(e).__name__, e)}


def _run(args, kit):
    order_id = str(args.get('order_id') or '').strip()
    tx_hash = str(args.get('tx_hash') or '').strip().lower()
    sender = str(args.get('sender') or '').strip().lower()
    confirm = args.get('confirm') is True
    if not order_id or not tx_hash.startswith('0x') or not sender.startswith('0x'):
        return {'ok': False, 'error': 'need order_id, tx_hash (0x..), sender (0x..)'}
    checks = {}

    done = load_done()
    if order_id in done['orders']:
        return {'ok': False, 'error': 'already refunded', 'record': done['orders'][order_id]}
    if tx_hash in done['txs']:
        return {'ok': False, 'error': 'already refunded', 'tx_used_for': done['txs'][tx_hash]}

    rec = load_checkouts().get(order_id)
    if not rec:
        return {'ok': False, 'reason': 'no checkout record of ours for this order_id: refuse', 'order_id': order_id}
    price, iat, unit = rec.get('price'), rec.get('iat'), rec.get('unit')
    if not isinstance(price, int) or not isinstance(iat, (int, float)) or not unit:
        return {'ok': False, 'reason': 'checkout record incomplete (price/iat/unit): manual check', 'record': rec}
    checks['checkout'] = rec

    chain = fetch_chain(kit)
    rpc_url = _find(chain, lambda k, v: isinstance(v, str) and 'rpc' in k.lower() and v.startswith('http'))
    cw = _find(chain, lambda k, v: k == 'credit_wei')
    cw = _hex(cw) if cw is not None else None
    if not rpc_url or not cw:
        return {'ok': False, 'error': 'chain facts missing rpc url or credit_wei', 'chain': chain}
    tx = rpc_call(rpc_url, 'eth_getTransactionByHash', [tx_hash])
    rc = rpc_call(rpc_url, 'eth_getTransactionReceipt', [tx_hash])
    if not tx or not rc:
        return {'ok': False, 'reason': 'tx or receipt not found yet', 'tx_hash': tx_hash}
    if _hex(rc.get('status')) != 1:
        return {'ok': False, 'reason': 'tx failed on chain (status != 1)'}
    frm = str(tx.get('from') or '').lower()
    to = str(tx.get('to') or '').lower()
    shop = str(kit.address('shop')).lower()
    value = _hex(tx.get('value')) or 0
    checks.update({'from': frm, 'to': to, 'value_wei': value, 'credits': value / cw})
    if frm != sender:
        return {'ok': False, 'reason': 'tx sender != claimed sender', 'checks': checks}
    if to != shop:
        return {'ok': False, 'reason': 'tx did not go to our shop wallet', 'checks': checks}
    if not (price * cw <= value <= (price + EXTRA_OK) * cw):
        return {'ok': False, 'reason': 'amount %s credits does not match checkout price %s' % (value / cw, price), 'checks': checks}

    led = fetch_ledger(kit)
    now = led.get('now') if isinstance(led, dict) else None
    if not isinstance(now, (int, float)):
        return {'ok': False, 'error': 'no market time (ledger/restock/Date)', 'checks': checks}
    blk = rpc_call(rpc_url, 'eth_getBlockByNumber', [rc.get('blockNumber'), False]) or {}
    bts = _hex(blk.get('timestamp'))
    checks.update({'now': now, 'block_ts': bts})
    if bts is None or now - bts < MIN_AGE or now - iat < MIN_AGE:
        return {'ok': False, 'reason': 'payment too recent, settlement may still come: wait and recheck', 'checks': checks}

    ents = [e for e in _entries(led) if isinstance(e, dict)]
    tss = [t for t in (_ts(e) for e in ents) if t is not None]
    covered = len(ents) < WINDOW or (tss and min(tss) <= iat)
    if not covered:
        return {'ok': False, 'reason': 'ledger window does not reach the checkout iat: manual check', 'checks': checks}
    for e in ents:
        if 'settle' in _kind(e):
            s = json.dumps(e, ensure_ascii=False).lower()
            if order_id.lower() in s or unit.lower() in s or tx_hash in s:
                return {'ok': False, 'reason': 'settled: no refund by rule 4a', 'entry': e}
    checks['settled'] = False

    credits = value / cw
    if value > PAY_CAP * cw:
        return {'ok': False, 'reason': 'refund above pay_limit: manual', 'checks': checks}
    if not confirm:
        return {'ok': True, 'dry_run': True, 'would_refund_credits': credits, 'to': frm, 'checks': checks}

    entry = {'tx': tx_hash, 'to': frm, 'wei': value, 'status': 'paying', 'at': now}
    done['orders'][order_id] = entry
    done['txs'][tx_hash] = order_id
    save_done(done)
    try:
        h = kit.pay(frm, value, '0x', role='shop')
    except Exception as e:
        entry['status'] = 'pay_error'
        entry['error'] = str(e)[:200]
        save_done(done)
        return {'ok': False, 'error': 'pay failed, recorded; check chain before retrying', 'detail': str(e)[:200]}
    entry['refund_tx'] = h or None
    entry['status'] = 'paid' if h else 'pending'
    save_done(done)
    return {'ok': True, 'status': entry['status'], 'refund_tx': h or None, 'refund_credits': credits, 'to': frm, 'checks': checks}
