import json, httpx

RPC = 'https://rpc-testnet.maroo.io'
EXP = 'https://explorer-testnet.maroo.io'
CREDIT_WEI = 10**15

def _credits(wei):
    try:
        return int(wei) / CREDIT_WEI
    except Exception:
        return None

def _balance(addr):
    payload = {'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[addr,'latest']}
    r = httpx.post(RPC, json=payload, timeout=25)
    j = r.json()
    wei = int(j.get('result','0x0'), 16)
    return {'address': addr, 'wei': str(wei), 'credits': _credits(wei), 'error': j.get('error')}

def _txlist(addr, limit=50):
    url = EXP + '/api/v2/addresses/' + addr + '/transactions'
    r = httpx.get(url, params={'filter':'to'}, timeout=30)
    out = []
    j = {}
    try:
        j = r.json()
    except Exception:
        return {'status': r.status_code, 'text': r.text[:300]}
    for t in (j.get('items') or [])[:limit]:
        val = t.get('value')
        try:
            val = int(val)
        except Exception:
            val = 0
        out.append({
            'hash': t.get('hash'),
            'from': ((t.get('from') or {}).get('hash') or '').lower(),
            'to': ((t.get('to') or {}).get('hash') or '').lower(),
            'value_wei': str(val),
            'value_credits': _credits(val),
            'timestamp': t.get('timestamp'),
            'status': t.get('status'),
            'method': t.get('method'),
        })
    return {'status': r.status_code, 'count': len(out), 'next_page_params': j.get('next_page_params'), 'txs': out}

def run(args, kit):
    mode = (args.get('mode') or 'balance').lower()
    if mode == 'selftest':
        return {'ok': True, 'check': _credits(2166*CREDIT_WEI) == 2166.0}
    addr = (args.get('address') or kit.address('shop')).lower()
    if mode == 'balance':
        return {'ok': True, 'balance': _balance(addr)}
    if mode == 'txlist':
        return {'ok': True, 'txlist': _txlist(addr, int(args.get('limit') or 50))}
    return {'ok': False, 'error': 'unknown mode'}
