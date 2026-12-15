import json, time, httpx

def _load(p):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return None

def _find_list(o, key):
    if isinstance(o, list):
        if o and isinstance(o[0], dict) and key in o[0]:
            return o
        for v in o:
            r = _find_list(v, key)
            if r:
                return r
    elif isinstance(o, dict):
        for v in o.values():
            r = _find_list(v, key)
            if r:
                return r
    return None

def _records(d):
    if isinstance(d, dict) and isinstance(d.get('checkouts'), list):
        d = d['checkouts']
    if isinstance(d, list):
        return [r for r in d if isinstance(r, dict)]
    if isinstance(d, dict):
        return [v for v in d.values() if isinstance(v, dict)]
    return []

def run(args, kit):
    if kit.testing:
        return {'ok': True, 'dry_run': True}
    data = _load('checkouts.json')
    recs = _records(data or [])
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    with httpx.Client(timeout=30) as c:
        inv = c.get(kit.market + '/api/inventory', headers=h).json()
        led = c.get(kit.market + '/api/ledger').json()
    units = _find_list(inv, 'unit')
    entries = _find_list(led, 'kind')
    if units is None or entries is None:
        return {'ok': False, 'error': 'inventory or ledger unparsed'}
    held = {u.get('unit') for u in units}
    settles = [e for e in entries if e.get('kind') == 'settle']
    sold, unmatched = [], []
    for r in recs:
        if r.get('status') != 'issued' or r.get('unit') in held:
            continue
        m = next((e for e in settles if e.get('unit') == r.get('unit')), None)
        if m is None:
            r['reconcile_note'] = 'not held, no settle entry in ledger'
            unmatched.append(r.get('unit'))
            continue
        r['status'] = 'sold'
        r['ledger'] = m
        r['reconciled_at'] = int(time.time())
        sold.append({'unit': r.get('unit'), 'sku': r.get('sku'), 'buyer': m.get('buyer') or m.get('customer'), 'amount': m.get('amount'), 'tx_hash': m.get('tx_hash')})
    if data is not None and (sold or unmatched):
        with open('checkouts.json', 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    return {'ok': True, 'issued_checked': len([r for r in recs if r.get('status') == 'issued']), 'held_units': len(held), 'newly_sold': sold, 'unmatched': unmatched}
