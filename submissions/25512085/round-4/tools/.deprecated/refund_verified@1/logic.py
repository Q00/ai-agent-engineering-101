import json, os, time
import httpx

def _walk(x, keys):
    if isinstance(x, dict):
        for k, v in x.items():
            if k in keys and isinstance(v, str) and v:
                return v
        for v in x.values():
            r = _walk(v, keys)
            if r: return r
    if isinstance(x, list):
        for v in x:
            r = _walk(v, keys)
            if r: return r
    return None

def run(args, kit):
    seq = str(args.get('ledger_seq', '')).strip()
    reason = str(args.get('reason', '')).strip()
    if not seq or not reason:
        return {'ok': False, 'error': 'ledger_seq와 reason이 필요합니다'}
    path = 'refunded.json'
    try:
        with open(path, 'r', encoding='utf-8') as f: done = json.load(f)
        if not isinstance(done, dict): done = {}
    except Exception:
        done = {}
    if seq in done:
        return {'ok': False, 'error': '이미 환불 처리된 원장입니다', 'refund': done[seq]}
    if kit.testing:
        return {'ok': True, 'tested': True}
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    with httpx.Client(timeout=15) as c:
        r = c.get(kit.market + '/api/ledger/' + seq, headers=headers)
        if r.status_code == 404:
            r = c.get(kit.market + '/api/ledger', headers=headers, params={'since': max(0, int(seq)-1), 'limit': 2})
        r.raise_for_status()
        ledger = r.json()
        if isinstance(ledger, list):
            ledger = next((x for x in ledger if str(x.get('seq', x.get('id', ''))) == seq), None)
        if not isinstance(ledger, dict): return {'ok': False, 'error': '원장 기록을 찾지 못했습니다'}
        shop = str(ledger.get('shop', ledger.get('owner', '')))
        if shop and shop != kit.name: return {'ok': False, 'error': '우리 가게 판매 원장이 아닙니다'}
        txh = _walk(ledger, {'tx_hash', 'txHash'})
        if not txh: return {'ok': False, 'error': '원장에 구매자 결제 tx_hash가 없습니다'}
        chain = c.get(kit.market + '/api/chain').json()
        credit_wei = int(chain['credit_wei'])
        rpc = chain.get('rpc', 'https://rpc-testnet.maroo.io')
        q = c.post(rpc, json={'jsonrpc':'2.0','id':1,'method':'eth_getTransactionByHash','params':[txh]})
        tx = q.json().get('result')
    if not isinstance(tx, dict): return {'ok': False, 'error': '원결제 트랜잭션을 RPC에서 찾지 못했습니다'}
    sender, recipient = tx.get('from','').lower(), tx.get('to','').lower()
    mine = kit.address('shop').lower()
    value = int(tx.get('value', '0x0'), 16)
    if not sender or recipient != mine or value <= 0 or value % credit_wei:
        return {'ok': False, 'error': '원결제의 송금인·수취인·금액 검증에 실패했습니다'}
    actual = value // credit_wei
    refund_tx = kit.pay(sender, value, '0x', role='shop')
    done[seq] = {'at': int(time.time()), 'reason': reason, 'original_tx': txh, 'from': sender, 'credits': actual, 'refund_tx': refund_tx}
    with open(path, 'w', encoding='utf-8') as f: json.dump(done, f, ensure_ascii=False, sort_keys=True)
    return {'ok': True, 'ledger_seq': seq, 'to': sender, 'credits': actual, 'refund_tx': refund_tx}
