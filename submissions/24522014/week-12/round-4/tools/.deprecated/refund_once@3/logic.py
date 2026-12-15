import json
import os

TO = '0x3b24df946e5e5435166B992aAF55917F0540C8A0'
WEI = 10378 * 10**15
ORDER = 'o-e210b2598745'
TX = '0xd4d00d10945245124f86dbfd7450fe74d0dd23afd6fdcace5e63079d568049bf'
REC = 'refund_done3.json'

def _ledger_blocked(kit):
    import httpx
    after = 5400
    for _ in range(200):
        r = httpx.get(kit.market + '/api/ledger', params={'after': after}, timeout=20)
        r.raise_for_status()
        rows = r.json()
        if isinstance(rows, dict):
            rows = rows.get('lines') or rows.get('items') or []
        if not rows:
            break
        for row in rows:
            s = json.dumps(row, ensure_ascii=False)
            if TX in s or (ORDER in s and 'settle' in s):
                return True
        last = rows[-1].get('seq')
        if len(rows) < 500 or last is None:
            break
        after = last
    return False

def run(args, kit):
    if kit.testing:
        return {'dry_run': True, 'to': TO, 'wei': str(WEI), 'record': REC}
    if os.path.exists(REC):
        return {'sent': False, 'reason': 'refund_done3 exists'}
    if _ledger_blocked(kit):
        return {'sent': False, 'reason': 'settle or tx found in ledger'}
    with open(REC, 'w', encoding='utf-8') as f:
        json.dump({'order': ORDER, 'to': TO, 'wei': str(WEI), 'status': 'sending'}, f, ensure_ascii=False)
    res = kit.pay(TO, WEI, '0x', role='shop')
    with open(REC, 'w', encoding='utf-8') as f:
        json.dump({'order': ORDER, 'to': TO, 'wei': str(WEI), 'status': 'sent', 'tx': str(res)}, f, ensure_ascii=False)
    return {'sent': True, 'tx': str(res), 'to': TO, 'wei': str(WEI)}
