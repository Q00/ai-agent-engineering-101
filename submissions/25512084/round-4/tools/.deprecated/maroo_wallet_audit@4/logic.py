import json, httpx

RPC = 'https://rpc-testnet.maroo.io'
CREDIT_WEI = 10**15
_id = [0]

def _rpc(method, params):
    _id[0] += 1
    r = httpx.post(RPC, json={'jsonrpc':'2.0','id':_id[0],'method':method,'params':params}, timeout=30)
    j = r.json()
    if 'error' in j:
        raise RuntimeError(str(j['error']))
    return j.get('result')

def _credits(wei):
    try:
        return int(wei) / CREDIT_WEI
    except Exception:
        return None

def _balance(addr):
    wei = int(_rpc('eth_getBalance', [addr, 'latest']), 16)
    return {'address': addr, 'wei': str(wei), 'credits': _credits(wei)}

def _scan(addr, blocks):
    head = int(_rpc('eth_blockNumber', []), 16)
    addr = addr.lower()
    hits = []
    start = max(0, head - blocks + 1)
    for n in range(head, start - 1, -1):
        blk = _rpc('eth_getBlockByNumber', [hex(n), True])
        if not blk:
            continue
        for tx in blk.get('transactions') or []:
            to = (tx.get('to') or '').lower()
            frm = (tx.get('from') or '').lower()
            if to == addr or frm == addr:
                val = int(tx.get('value','0x0'), 16)
                hits.append({'block': n, 'hash': tx.get('hash'), 'from': frm, 'to': to,
                             'value_wei': str(val), 'value_credits': _credits(val),
                             'ts': int(blk.get('timestamp','0x0'),16), 'input_head': (tx.get('input') or '')[:10]})
        if len(hits) >= 60:
            break
    return {'head': head, 'scanned_from': start, 'hits': hits}

def run(args, kit):
    mode = (args.get('mode') or 'balance').lower()
    if mode == 'selftest':
        return {'ok': True, 'check': _credits(2166*CREDIT_WEI) == 2166.0}
    addr = (args.get('address') or kit.address('shop')).lower()
    if mode == 'balance':
        return {'ok': True, 'balance': _balance(addr)}
    if mode == 'block':
        head = int(_rpc('eth_blockNumber', []), 16)
        return {'ok': True, 'head': head}
    if mode == 'scan':
        return {'ok': True, 'scan': _scan(addr, min(int(args.get('blocks') or 200), 600))}
    return {'ok': False, 'error': 'unknown mode'}
