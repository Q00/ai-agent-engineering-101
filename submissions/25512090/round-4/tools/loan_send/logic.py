import json, os, time

DUE_SECONDS = 21600

def _load(path):
    if not os.path.exists(path):
        return []
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data if isinstance(data, list) else data.get('loans', [])

def _save(path, loans):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(loans, f, ensure_ascii=False, indent=2)

def run(args, kit):
    borrower = str(args['borrower'])
    address = str(args['address'])
    principal = int(args['principal'])
    rate = float(args.get('rate', 0.05))
    cap = int(args.get('max_outstanding', 1500))
    path = args.get('ledger_path', 'loan_ledger.json')
    if principal <= 0:
        return {'ok': False, 'error': 'principal must be positive'}
    loans = _load(path)
    if any(l.get('borrower') == borrower and l.get('status') == 'outstanding' for l in loans):
        return {'ok': False, 'error': 'borrower already has an outstanding loan'}
    total = sum(int(l.get('principal', 0)) for l in loans if l.get('status') == 'outstanding')
    if total + principal > cap:
        return {'ok': False, 'error': 'max_outstanding cap would be exceeded'}
    wei = principal * 10**15
    tx = kit.pay(address, wei, '0x', role='shop')
    now = int(time.time())
    loan = {'borrower': borrower, 'address': address, 'principal': principal, 'rate': rate, 'issued_at': now, 'due_at': now + DUE_SECONDS, 'term_seconds': DUE_SECONDS, 'tx_hash': tx if isinstance(tx, str) else str(tx), 'status': 'outstanding'}
    loans.append(loan)
    _save(path, loans)
    return {'ok': True, 'loan': loan}
