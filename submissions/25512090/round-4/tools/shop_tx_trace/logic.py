import httpx

def _rpc(method, params):
    r = httpx.post('https://rpc-testnet.maroo.io', json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, timeout=20)
    return r.json().get('result')

def run(args, kit):
    hashes = args.get('tx_hashes') or []
    out = []
    for h in hashes[:10]:
        tx = _rpc('eth_getTransactionByHash', [h]) or {}
        rc = _rpc('eth_getTransactionReceipt', [h]) or {}
        value = int(tx.get('value', '0x0'), 16) if tx else 0
        gas_used = int(rc.get('gasUsed', '0x0'), 16) if rc else 0
        price = int(rc.get('effectiveGasPrice', '0x0'), 16) if rc else 0
        out.append({'hash': h, 'to': tx.get('to'), 'from': tx.get('from'), 'value_wei': str(value), 'value_credits': value // 10**15, 'gasUsed': gas_used, 'effectiveGasPrice': str(price), 'fee_wei': str(gas_used * price), 'status': rc.get('status')})
    return {'count': len(out), 'txs': out}
