import httpx

RPC = 'https://rpc-testnet.maroo.io'

def _call(c, m, p):
    r = c.post(RPC, json={'jsonrpc': '2.0', 'id': 1, 'method': m, 'params': p})
    return r.json().get('result')

def run(args, kit):
    tx = str(args.get('tx', '')).strip()
    if not (tx.startswith('0x') and len(tx) == 66):
        return {'error': 'tx must be 0x + 64 hex'}
    with httpx.Client(timeout=15) as c:
        t = _call(c, 'eth_getTransactionByHash', [tx])
        rc = _call(c, 'eth_getTransactionReceipt', [tx])
    if not t:
        return {'error': 'tx not found'}
    v = int(t.get('value') or '0x0', 16)
    return {'from': t.get('from'), 'to': t.get('to'), 'value_wei': str(v),
            'value_credits': v / 10**15, 'input': (t.get('input') or '')[:200],
            'status': (rc or {}).get('status'), 'block': t.get('blockNumber')}
