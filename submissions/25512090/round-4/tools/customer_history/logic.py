import json, os, time

PATH = 'customer_history.json'

def _load():
    if os.path.exists(PATH):
        with open(PATH, encoding='utf-8') as f:
            return json.load(f)
    return {}

def _save(data):
    with open('customer_history.json.tmp', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace('customer_history.json.tmp', PATH)

def run(args, kit):
    data = _load()
    action = args.get('action', 'get')
    buyer = args.get('buyer')
    if not buyer:
        return {'error': 'buyer required'}
    if action == 'get':
        return {'buyer': buyer, 'history': data.get(buyer, [])}
    if action == 'record':
        if not args.get('seq') or not args.get('tx_hash'):
            return {'error': 'ledger evidence (seq, tx_hash) required'}
        rec = {'order': args.get('order'), 'sku': args.get('sku'), 'name': args.get('name'), 'amount': args.get('amount'), 'unit': args.get('unit'), 'tx_hash': args.get('tx_hash'), 'seq': args.get('seq'), 'recorded_at': int(time.time())}
        hist = data.setdefault(buyer, [])
        if any(h.get('tx_hash') == rec['tx_hash'] for h in hist):
            return {'buyer': buyer, 'history': hist, 'duplicate': True}
        hist.append(rec)
        _save(data)
        return {'buyer': buyer, 'history': hist}
    return {'error': 'unknown action'}
