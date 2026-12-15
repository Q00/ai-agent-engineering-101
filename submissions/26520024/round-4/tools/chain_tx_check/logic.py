import re
import httpx

HEX64 = re.compile(r'^0x[0-9a-fA-F]{64}$')
TRANSFER_SIG = 'a9059cbb'


def _low(x):
    return x.lower() if isinstance(x, str) else None


def _int(h):
    try:
        if h is None:
            return None
        if isinstance(h, int):
            return h
        return int(h, 16) if str(h).startswith('0x') else int(h)
    except Exception:
        return None


def load_chain(market):
    r = httpx.get(market + '/api/chain', timeout=8)
    if r.status_code != 200:
        return None, 'chain_http_%s' % r.status_code
    try:
        return r.json(), None
    except Exception:
        return None, 'chain_bad_json'


def _find(d, keys):
    if not isinstance(d, dict):
        return None
    for k in keys:
        if d.get(k) not in (None, ''):
            return d[k]
    for k in ('chain', 'maroo', 'data'):
        v = _find(d.get(k), keys) if isinstance(d.get(k), dict) else None
        if v not in (None, ''):
            return v
    return None


def rpc_call(url, method, params):
    r = httpx.post(url, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, timeout=10)
    if r.status_code != 200:
        return None, 'rpc_http_%s' % r.status_code
    j = r.json()
    if j.get('error'):
        return None, 'rpc_error: %s' % str(j['error'])[:200]
    return j.get('result'), None


def load_ledger(market):
    r = httpx.get(market + '/api/ledger', params={'after': -2000}, timeout=10)
    if r.status_code != 200:
        return None, 'ledger_http_%s' % r.status_code
    j = r.json()
    if isinstance(j, list):
        return j, None
    for k in ('entries', 'ledger', 'items', 'rows'):
        if isinstance(j.get(k), list):
            return j[k], None
    return [], None


def decode_transfer(data_hex):
    if not isinstance(data_hex, str):
        return None
    d = data_hex[2:] if data_hex.startswith('0x') else data_hex
    if len(d) < 8 + 128 or d[:8].lower() != TRANSFER_SIG:
        return None
    to = '0x' + d[8 + 24:8 + 64]
    amt = int(d[8 + 64:8 + 128], 16)
    return {'to': to, 'amount_wei': amt}


def run(args, kit):
    try:
        h = str((args or {}).get('tx_hash') or '').strip()
        if not HEX64.match(h):
            return {'ok': False, 'error': 'invalid_tx_hash', 'hint': '0x + 64 hex'}
        h = h.lower()
        try:
            ours = _low(kit.address('shop'))
        except Exception:
            ours = None
        try:
            chain, err = load_chain(kit.market)
        except Exception as e:
            return {'ok': False, 'error': 'chain_unreachable: %s' % str(e)[:150]}
        if err:
            return {'ok': False, 'error': err}
        rpc = _find(chain, ['rpc_url', 'rpc', 'rpcUrl', 'url', 'rpc_http'])
        if isinstance(rpc, list):
            rpc = rpc[0] if rpc else None
        credit_wei = _int(_find(chain, ['credit_wei', 'creditWei']))
        if not rpc:
            return {'ok': False, 'error': 'no_rpc_url_in_chain', 'chain_keys': list(chain.keys())[:20] if isinstance(chain, dict) else None}
        host = httpx.URL(rpc).host
        try:
            tx, err = rpc_call(rpc, 'eth_getTransactionByHash', [h])
            if err:
                return {'ok': False, 'error': err, 'rpc_host': host}
            if not tx:
                return {'ok': False, 'error': 'not_found', 'tx_hash': h}
            rc, rerr = rpc_call(rpc, 'eth_getTransactionReceipt', [h])
        except Exception as e:
            return {'ok': False, 'error': 'rpc_unreachable', 'rpc_host': host, 'detail': str(e)[:150]}
        status = 'pending'
        block = _int(tx.get('blockNumber'))
        if rc:
            s = _int(rc.get('status'))
            status = 'success' if s == 1 else ('failed' if s == 0 else 'unknown')
            block = _int(rc.get('blockNumber')) or block
        frm, to = _low(tx.get('from')), _low(tx.get('to'))
        val = _int(tx.get('value')) or 0
        cr = (lambda w: (w // credit_wei) if credit_wei else None)
        tt = decode_transfer(tx.get('input') or tx.get('data'))
        if tt:
            tt = {'token': to, 'to': tt['to'], 'amount_wei': str(tt['amount_wei']),
                  'amount_credits': cr(tt['amount_wei']), 'to_is_our_wallet': bool(ours) and tt['to'] == ours}
        out = {'ok': True, 'tx_hash': h, 'status': status, 'block': block, 'from': frm, 'to': to,
               'value_wei': str(val), 'value_credits': cr(val), 'credit_wei': credit_wei,
               'to_is_our_wallet': bool(ours) and to == ours,
               'from_is_our_wallet': bool(ours) and frm == ours,
               'token_transfer': tt, 'receipt_error': rerr if not rc else None}
        matches, lerr = [], None
        try:
            rows, lerr = load_ledger(kit.market)
            for e in rows or []:
                if not isinstance(e, dict):
                    continue
                kind = e.get('kind') or e.get('type')
                d = e.get('data') if isinstance(e.get('data'), dict) else e
                etx = _low(d.get('tx') or d.get('tx_hash') or e.get('tx'))
                buyer = _low(d.get('buyer') or d.get('from') or d.get('buyer_wallet'))
                m = 'tx' if etx == h else ('buyer' if (kind == 'settle' and frm and buyer == frm) else None)
                if m and (kind == 'settle' or m == 'tx'):
                    matches.append({'seq': e.get('seq'), 'kind': kind, 'ts': e.get('ts'), 'sku': d.get('sku') or d.get('item'),
                                    'unit': d.get('unit'), 'amount': d.get('amount', d.get('price')), 'buyer': buyer, 'tx': etx, 'match': m})
        except Exception as ex:
            lerr = 'ledger_unreachable: %s' % str(ex)[:120]
        matches.sort(key=lambda x: (x['match'] != 'tx', -(x['seq'] or 0) if isinstance(x['seq'], int) else 0))
        out['ledger_matches'] = matches[:10]
        out['ledger_match_count'] = len(matches)
        out['ledger_error'] = lerr
        return out
    except Exception as e:
        return {'ok': False, 'error': 'unexpected: %s' % str(e)[:200]}
