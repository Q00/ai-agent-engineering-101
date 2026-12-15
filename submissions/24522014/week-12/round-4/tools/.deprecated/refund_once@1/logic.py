import json
import os
import httpx

TO = '0x734c6779877041a1c61d4bc28de95e80246e1935'
TX_IN = '0xe0054ae7fafc7cf28f915af06bea8ace0e797e2f19269f9a16e22c54ed3d7ca7'
AMOUNT_WEI = 7235 * 10**15
DONE = 'refund_done.json'


def run(args, kit):
    if os.path.exists(DONE):
        return {'ok': False, 'why': 'refund_done.json exists, not sending', 'to': TO, 'wei': AMOUNT_WEI, 'sent': False}
    if kit.testing:
        return {'ok': True, 'to': TO, 'wei': AMOUNT_WEI, 'tx_in': TX_IN, 'sent': False}
    r = httpx.get(kit.market + '/api/ledger', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=30)
    body = r.text
    if TX_IN in body and 'settle' in body and body.find(TX_IN) >= 0:
        idx = body.find(TX_IN)
        if 'settle' in body[max(0, idx - 300): idx + 300]:
            return {'ok': False, 'why': 'ledger has settle for this tx, not sending', 'sent': False}
    with open(DONE, 'w', encoding='utf-8') as f:
        json.dump({'status': 'sending', 'to': TO, 'wei': AMOUNT_WEI, 'tx_in': TX_IN}, f, ensure_ascii=False)
    out = kit.pay(TO, AMOUNT_WEI, '0x', role='shop')
    with open(DONE, 'w', encoding='utf-8') as f:
        json.dump({'status': 'sent', 'to': TO, 'wei': AMOUNT_WEI, 'tx_in': TX_IN, 'tx_out': str(out)}, f, ensure_ascii=False)
    return {'ok': True, 'to': TO, 'wei': AMOUNT_WEI, 'tx_out': str(out), 'sent': True}
