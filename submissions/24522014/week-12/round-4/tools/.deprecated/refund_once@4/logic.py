import os, json
TO = '0x3b24df946e5e5435166B992aAF55917F0540C8A0'
WEI = 10378 * 10**15
DONE = 'refund_done4.json'

def run(args, kit):
    if os.path.exists(DONE):
        return {'status': 'already_done'}
    if not kit.testing:
        with open(DONE, 'w', encoding='utf-8') as f:
            json.dump({'to': TO, 'wei': WEI, 'status': 'sending'}, f)
    tx = kit.pay(TO, WEI, '0x', role='shop')
    if not kit.testing:
        with open(DONE, 'w', encoding='utf-8') as f:
            json.dump({'to': TO, 'wei': WEI, 'status': 'sent', 'tx': tx}, f)
    return {'status': 'sent', 'tx': tx, 'to': TO, 'wei': WEI}
