import re, httpx

RPC = 'https://rpc-testnet.maroo.io'
EXP = 'https://explorer-testnet.maroo.io'
CREDIT = 10 ** 15  # credit_wei from GET /api/chain

def rpc(method, h):
    r = httpx.post(RPC, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': [h]}, timeout=25)
    r.raise_for_status()
    j = r.json()
    if j.get('error'):
        raise RuntimeError(str(j['error'])[:200])
    return j.get('result')

def run(args, kit):
    tx = str(args.get('tx') or '')
    if tx:
        if not re.fullmatch(r'0x[0-9a-fA-F]{64}', tx):
            return {'error': 'bad tx'}
        t = rpc('eth_getTransactionByHash', tx)
        if not t:
            return {'error': 'tx not found'}
        rc = rpc('eth_getTransactionReceipt', tx)
        wei = int(t['value'], 16)
        return {'from': t['from'], 'to': t['to'], 'wei': str(wei), 'credits': wei / CREDIT,
                'status': int(rc['status'], 16) if rc else None,
                'block': int(t['blockNumber'], 16) if t.get('blockNumber') else None,
                'data': str(t.get('input') or '')[:140]}
    path = str(args.get('path') or '')
    if not path.startswith('/') or path.startswith('//') or '..' in path or re.search(r'[\s\\@]', path):
        return {'error': 'bad path'}
    r = httpx.get(EXP + path, timeout=30)
    a = max(0, int(args.get('start') or 0))
    n = max(1, min(8000, int(args.get('n') or 5000)))
    return {'status': r.status_code, 'length': len(r.text), 'text': r.text[a:a + n]}
