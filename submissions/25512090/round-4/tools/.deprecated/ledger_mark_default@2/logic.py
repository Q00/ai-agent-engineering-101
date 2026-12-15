import json, os

ADDR = '0x70e708a7264e1f4e98ace' + 'b3d313be1815841fd616'

def _entries(doc):
    if isinstance(doc, list):
        return doc
    if isinstance(doc, dict):
        for k in ('loans', 'entries', 'items'):
            if isinstance(doc.get(k), list):
                return doc[k]
        return [v for v in doc.values() if isinstance(v, dict)]
    return []

def _match(e, borrower):
    if not isinstance(e, dict):
        return False
    name = str(e.get('borrower', '')).lower()
    addr = str(e.get('address', '')).lower()
    names = {borrower.lower(), '골목상회'.lower()}
    return name in names or addr == ADDR

def run(args, kit):
    borrower = args.get('borrower', 'golmok')
    status = args.get('status', 'defaulted')
    fixture = args.get('fixture')
    path = 'loan_ledger.json'
    if fixture is not None:
        doc = fixture
    else:
        if not os.path.exists(path):
            return {'ok': False, 'error': 'loan_ledger.json not found'}
        with open(path, 'r', encoding='utf-8') as f:
            doc = json.load(f)
    updated = []
    for e in _entries(doc):
        if _match(e, borrower):
            e['status'] = status
            updated.append(e)
    if not updated:
        return {'ok': False, 'error': 'no entry for ' + borrower}
    if fixture is None:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    return {'ok': True, 'updated': len(updated), 'entry': updated[-1]}
