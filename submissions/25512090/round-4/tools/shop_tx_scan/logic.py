import httpx

def _rpc(method, params):
    r = httpx.post('https://rpc-testnet.maroo.io', json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, timeout=20)
    return r.json().get('result')

def run(args, kit):
    addr = kit.address('shop').lower()
    n = min(max(int(args.get('blocks', 200)), 1), 500)
    head = int(_rpc('eth_blockNumber', []), 16)
    found = []
    scanned = 0
    for b in range(head, max(0, head - n), -1):
        blk = _rpc('eth_getBlockByNumber', [hex(b), True]) or {}
        scanned += 1
        for tx in blk.get('transactions', []) or []:
            if str(tx.get('from', '')).lower() == addr:
                found.append((b, tx))
        if len(found) >= 20:
            break
    txs = []
    for b, tx in reversed(found[-20:]):
        h = tx.get('hash')
        rc = _rpc('eth_getTransactionReceipt', [h]) or {}
        value = int(tx.get('value', '0x0'), 16)
        gas_used = int(rc.get('gasUsed', '0x0'), 16) if rc else 0
        price = int(rc.get('effectiveGasPrice', '0x0'), 16) if rc else 0
        txs.append({'block': b, 'hash': h, 'to': tx.get('to'), 'value_credits': value // 10**15, 'value_wei': str(value), 'gasUsed': gas_used, 'effectiveGasPrice': str(price), 'fee_wei': str(gas_used * price), 'status': rc.get('status') if rc else None})
    return {'head': head, 'scanned': scanned, 'count': len(txs), 'txs': txs}
