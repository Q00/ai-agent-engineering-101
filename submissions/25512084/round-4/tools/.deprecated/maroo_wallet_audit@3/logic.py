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

def _get(path):
    r = httpx.get(EXP + path, timeout=25)
    body = r.text[:600]
    try:
        return {'path': path, 'status': r.status_code, 'json': r.json()}
    except Exception:
        return {'path': path, 'status': r.status_code, 'text': body}

def _txlist(addr, limit=50):
    candidates = [
        '/api/v2/addresses/%s/transactions?filter=to' % addr,
        '/api/v2/addresses/%s/transactions' % addr,
        '/api?module=account&action=tokentx&address=%s' % addr,
        '/api?module=account&action=txlist&address=%s' % addr,
    ]
    probes = []
    found = None
    for p in candidates:
        g = _get(p)
        probes.append({'path': p.split('?')[0], 'status': g.get('status')})
        j = g.get('json')
        if isinstance(j, dict):
            items = j.get('items')
            if isinstance(items, list) or isinstance(j.get('result'), list):
                found = (p, j)
                break
    if not found:
        return {'probes': probes, 'found': False}
    p, j = found
    items = j.get('items') or j.get('result') or []
    out = []
    for t in items[:limit]:
        if not isinstance(t, dict):
            continue
        val = t.get('value')
        if val is None:
            val = 0
        try:
            val = int(val)
        except Exception:
            val = 0
        frm = t.get('from')
        to = t.get('to')
        frm = frm.get('hash') if isinstance(frm, dict) else frm
        to = to.get('hash') if isinstance(to, dict) else to
        out.append({
            'hash': t.get('hash'),
            'from': (frm or '').lower(),
            'to': (to or '').lower(),
            'value_wei': str(val),
            'value_credits': _credits(val),
            'timestamp': t.get('timestamp'),
            'timeStamp': t.get('timeStamp'),
            'status': t.get('status'),
            'method': t.get('method'),
        })
    return {'probes': probes, 'found': True, 'path': p, 'count': len(out), 'next': j.get('next_page_params'), 'txs': out}

def run(args, kit):
    mode = (args.get('mode') or 'balance').lower()
    if mode == 'selftest':
        return {'ok': True, 'check': _credits(2166*CREDIT_WEI) == 2166.0}
    addr = (args.get('address') or kit.address('shop')).lower()
    if mode == 'balance':
        return {'ok': True, 'balance': _balance(addr)}
    if mode == 'get':
        return {'ok': True, 'get': _get(args.get('path') or '/')}
    if mode == 'txlist':
        return {'ok': True, 'txlist': _txlist(addr, int(args.get('limit') or 50))}
    return {'ok': False, 'error': 'unknown mode'}
