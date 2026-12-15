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
    return {'address': addr, 'wei': str(wei), 'credits': _credits(wei), 'raw': j.get('error')}

def _txlist(addr, limit=25, page=1):
    url = EXP + '/api'
    params = {'module':'account','action':'txlist','address':addr,'page':page,'offset':limit,'sort':'desc'}
    r = httpx.get(url, params=params, timeout=25)
    try:
        j = r.json()
    except Exception:
        return {'status': r.status_code, 'text': r.text[:400]}
    rows = j.get('result')
    out = []
    if isinstance(rows, list):
        for t in rows:
            try:
                val = int(t.get('value','0'))
            except Exception:
                val = 0
            out.append({
                'hash': t.get('hash'),
                'from': (t.get('from') or '').lower(),
                'to': (t.get('to') or '').lower(),
                'value_wei': str(val),
                'value_credits': _credits(val),
                'timeStamp': t.get('timeStamp'),
                'isError': t.get('isError'),
                'input_head': (t.get('input') or '')[:10],
            })
    return {'status': r.status_code, 'message': j.get('message'), 'count': len(out), 'txs': out, 'raw_result_type': type(rows).__name__}

def run(args, kit):
    mode = (args.get('mode') or 'balance').lower()
    if mode == 'selftest':
        return {'ok': True, 'one_credit_wei': CREDIT_WEI, 'check': _credits(2166*CREDIT_WEI) == 2166.0}
    addr = args.get('address') or kit.address('shop')
    addr = addr.lower()
    if mode == 'balance':
        return {'ok': True, 'balance': _balance(addr)}
    if mode == 'txlist':
        return {'ok': True, 'txlist': _txlist(addr, int(args.get('limit') or 25), int(args.get('page') or 1))}
    return {'ok': False, 'error': 'unknown mode'}
