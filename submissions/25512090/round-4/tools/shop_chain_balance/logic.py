import httpx

def run(args, kit):
    addr = kit.address('shop')
    r = httpx.post('https://rpc-testnet.maroo.io', json={'jsonrpc': '2.0', 'id': 1, 'method': 'eth_getBalance', 'params': [addr, 'latest']}, timeout=20)
    data = r.json()
    if 'result' not in data:
        return {'error': str(data)[:300]}
    wei = int(data['result'], 16)
    credit_wei = 10**15
    return {'address': addr, 'wei': str(wei), 'credits': wei // credit_wei, 'remainder_wei': wei % credit_wei}
