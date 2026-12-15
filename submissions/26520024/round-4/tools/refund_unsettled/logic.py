import json, re, httpx

def _rpc(url, method, params):
    r = httpx.post(url, json={'jsonrpc':'2.0','id':1,'method':method,'params':params}, timeout=20)
    return r.json().get('result')

def run(args, kit):
    tx = str(args.get('tx_hash',''))
    sender = str(args.get('sender',''))
    try:
        amount = int(args.get('amount', 0))
    except Exception:
        return {'ok': False, 'reason': 'bad amount'}
    confirm = bool(args.get('confirm', False))
    if not re.fullmatch(r'0x[0-9a-fA-F]{64}', tx):
        return {'ok': False, 'reason': 'bad tx_hash'}
    if not re.fullmatch(r'0x[0-9a-fA-F]{40}', sender):
        return {'ok': False, 'reason': 'bad sender'}
    if amount <= 0 or amount > 4000:
        return {'ok': False, 'reason': 'bad amount'}
    try:
        done = json.load(open('refunds_done.json'))
    except Exception:
        done = []
    for d in done:
        if d.get('tx_hash','').lower() == tx.lower() or d.get('sender','').lower() == sender.lower():
            return {'ok': False, 'reason': 'already refunded'}
    ch = httpx.get(kit.market + '/api/chain', timeout=20).json()
    rpc = ch.get('rpc') or ch.get('rpc_url') or ch.get('url')
    cw = int(ch.get('credit_wei'))
    t = _rpc(rpc, 'eth_getTransactionByHash', [tx])
    rc = _rpc(rpc, 'eth_getTransactionReceipt', [tx])
    if not t or not rc or rc.get('status') != '0x1':
        return {'ok': False, 'reason': 'tx not found or failed'}
    if t['from'].lower() != sender.lower():
        return {'ok': False, 'reason': 'sender mismatch'}
    if (t.get('to') or '').lower() != kit.address('shop').lower():
        return {'ok': False, 'reason': 'not paid to us'}
    if int(t['value'], 16) < amount * cw:
        return {'ok': False, 'reason': 'value below amount'}
    led = httpx.get(kit.market + '/api/ledger?after=-2000', timeout=30).text
    if tx.lower() in led.lower():
        return {'ok': False, 'reason': 'ledger mentions this tx: settled'}
    if not confirm:
        return {'ok': True, 'dry_run': True, 'would_pay': amount, 'to': sender}
    rt = kit.pay(sender, amount * cw, '0x', role='shop')
    done.append({'tx_hash': tx, 'sender': sender, 'amount': amount, 'refund_tx': rt})
    json.dump(done, open('refunds_done.json', 'w'))
    return {'ok': True, 'paid': True, 'refund_tx': rt}
