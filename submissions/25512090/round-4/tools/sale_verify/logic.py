import json, os
CK = 'checkouts.json'
SHOP = 'jaehoonang'

def _load():
    if not os.path.exists(CK):
        return 'list', []
    with open(CK, encoding='utf-8') as f:
        d = json.load(f)
    if isinstance(d, list):
        return 'list', d
    if isinstance(d, dict) and isinstance(d.get('checkouts'), list):
        return 'wrap', d['checkouts']
    if isinstance(d, dict):
        recs = []
        for k, v in d.items():
            if isinstance(v, dict):
                v = dict(v)
                v.setdefault('checkout_id', k)
                recs.append(v)
        return 'map', recs
    return 'list', []

def _save(shape, recs):
    if shape == 'wrap':
        out = {'checkouts': recs}
    elif shape == 'map':
        out = {r['checkout_id']: r for r in recs}
    else:
        out = recs
    with open(CK, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

def run(args, kit):
    cid = str(args.get('checkout_id', '')).strip()
    receipt = args.get('receipt')
    if not cid or not isinstance(receipt, dict):
        return {'ok': False, 'reason': 'checkout_id and receipt are required'}
    shape, recs = _load()
    rec = next((r for r in recs if r.get('checkout_id') == cid or r.get('id') == cid), None)
    if rec is None:
        return {'ok': False, 'reason': 'unknown checkout_id'}
    if rec.get('status') != 'issued':
        return {'ok': False, 'reason': 'checkout status is ' + str(rec.get('status'))}
    if receipt.get('shop') != SHOP:
        return {'ok': False, 'reason': 'receipt shop mismatch'}
    if receipt.get('unit') != rec.get('unit') or receipt.get('sku') != rec.get('sku'):
        return {'ok': False, 'reason': 'receipt unit or sku mismatch'}
    try:
        if int(receipt.get('amount')) != int(rec.get('price')):
            return {'ok': False, 'reason': 'receipt amount mismatch'}
    except Exception:
        return {'ok': False, 'reason': 'receipt amount unreadable'}
    if not receipt.get('tx_hash'):
        return {'ok': False, 'reason': 'receipt has no tx_hash'}
    rec['status'] = 'sold'
    rec['order'] = receipt.get('order')
    rec['tx_hash'] = receipt.get('tx_hash')
    _save(shape, recs)
    return {'ok': True, 'checkout_id': cid, 'unit': rec.get('unit'), 'sku': rec.get('sku'), 'amount': rec.get('price')}
