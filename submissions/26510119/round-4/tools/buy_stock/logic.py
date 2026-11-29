import httpx
import json

MARKET = 'https://market.ourolabs.ai'
MAX_LOT = 1500000

def _body(r):
    try:
        return r.json()
    except Exception:
        return r.text[:2000]

def run(args, kit):
    sku = str(args.get('sku', '')).strip() if isinstance(args, dict) else ''
    try:
        qty = int(args.get('qty', 0))
    except Exception:
        qty = 0
    if not sku or qty < 1 or qty > 20:
        return {'error': 'need sku and qty 1 to 20'}
    rs = httpx.get(MARKET + '/api/restock', timeout=30).json()
    if not rs.get('open'):
        return {'error': 'restock closed', 'restock': rs}
    tok = kit.token('shop')
    h = {'authorization': 'Bearer ' + tok, 'content-type': 'application/json'}
    r = httpx.post(MARKET + '/api/supply', headers=h, json={'sku': sku, 'qty': qty}, timeout=60)
    if r.status_code != 402:
        return {'status': r.status_code, 'body': _body(r)}
    q = r.json()
    total = q.get('total')
    if not isinstance(total, (int, float)) or total > MAX_LOT:
        return {'refused': True, 'total': total, 'max_lot': MAX_LOT, 'quote': q}
    pay = q['pay']
    tx_hash = kit.pay(pay['to'], int(pay['wei']), pay['data'], 'shop')
    r2 = httpx.post(MARKET + '/api/supply', headers=h, json={'quote': q['quote'], 'tx_hash': tx_hash}, timeout=120)
    return {'status': r2.status_code, 'body': _body(r2), 'paid_tx': tx_hash, 'total': total}
