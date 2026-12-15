import os, json
import httpx

REFUND_TO = '0x734C6779877041A1C61d4Bc28De95E80246E1935'
AMOUNT = 7235 * 10**15
ORIG_TX = '0xe0054ae7fafc7cf28f915af06bea8ace0e797e2f19269f9a16e22c54ed3d7ca7'
DONE = 'refund_done2.json'

def _settled(kit):
    hdr = {'authorization': 'Bearer ' + kit.token('shop')}
    after = 0
    for _ in range(500):
        r = httpx.get(kit.market + '/api/ledger', params={'after': after}, headers=hdr, timeout=30)
        r.raise_for_status()
        body = r.text
        if ORIG_TX in body or ORIG_TX.lower() in body.lower():
            return True
        j = r.json()
        nxt = j.get('next') if isinstance(j, dict) else None
        if nxt is None or nxt == after:
            return False
        after = nxt
    raise RuntimeError('ledger not fully read')

def run(args, kit):
    exists = os.path.exists(DONE)
    if kit.testing:
        return {'ok': not exists, 'to': REFUND_TO, 'wei': AMOUNT, 'exists': exists}
    if exists:
        return {'ok': False, 'reason': 'refund_done2.json exists'}
    if _settled(kit):
        return {'ok': False, 'reason': 'tx already settled in ledger'}
    with open(DONE, 'w', encoding='utf-8') as f:
        json.dump({'status': 'sending', 'to': REFUND_TO, 'wei': AMOUNT, 'orig_tx': ORIG_TX}, f)
    tx = kit.pay(REFUND_TO, AMOUNT, '0x', role='shop')
    with open(DONE, 'w', encoding='utf-8') as f:
        json.dump({'status': 'sent', 'to': REFUND_TO, 'wei': AMOUNT, 'orig_tx': ORIG_TX, 'tx': tx}, f)
    return {'ok': True, 'tx': tx}
