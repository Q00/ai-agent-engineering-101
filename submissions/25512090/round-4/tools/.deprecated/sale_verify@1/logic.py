import json, os

PATH = 'checkouts.json'

def _load():
    if os.path.exists(PATH):
        try:
            with open(PATH, encoding='utf-8') as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except Exception:
            return []
    return []

def run(args, kit):
    cid = str(args.get('checkout_id', '')).strip()
    receipt = args.get('receipt')
    if not cid or not isinstance(receipt, dict):
        return {'ok': False, 'reason': 'checkout_id and receipt are required'}
    records = _load()
    rec = None
    for r in records:
        if r.get('id') == cid:
            rec = r
            break
    if rec is None:
        return {'ok': False, 'reason': 'unknown checkout_id'}
    if rec.get('status') != 'issued':
        return {'ok': False, 'reason': 'checkout status is ' + str(rec.get('status'))}
    if receipt.get('shop') != 'jaehoonang':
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
    with open(PATH, 'w', encoding='utf-8') as f:
        json.dump(records, f, ensure_ascii=False)
    return {'ok': True, 'checkout_id': cid, 'unit': rec.get('unit'), 'sku': rec.get('sku'), 'amount': rec.get('price')}
