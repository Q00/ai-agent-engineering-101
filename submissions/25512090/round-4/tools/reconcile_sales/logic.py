import json, os, httpx

def _records(data):
    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict) and isinstance(data.get('checkouts'), list):
        rows = data['checkouts']
    elif isinstance(data, dict):
        rows = list(data.values())
    else:
        rows = []
    return [r for r in rows if isinstance(r, dict)]

def _scan_ledger(market):
    idx = {}
    after = 0
    with httpx.Client(timeout=30) as c:
        for _ in range(400):
            j = c.get(market + '/api/ledger', params={'after': after}).json()
            if isinstance(j, list):
                rows = j
            else:
                rows = next((v for v in j.values() if isinstance(v, list)), []) if isinstance(j, dict) else []
            if not rows:
                break
            for e in rows:
                if not isinstance(e, dict) or e.get('kind') != 'settle':
                    continue
                d = e.get('data') or {}
                u = d.get('unit')
                if u and u not in idx:
                    idx[u] = {'seq': e.get('seq'), 'order': d.get('order'), 'buyer': d.get('buyer'), 'amount': d.get('amount'), 'tx_hash': d.get('tx_hash')}
            last = rows[-1].get('seq', after) if isinstance(rows[-1], dict) else after
            if last <= after or len(rows) < 500:
                break
            after = last
    return idx

def run(args, kit):
    fx = args.get('fixture')
    if fx:
        held = set(fx['held'])
        data = fx['checkouts']
        idx = fx['ledger']
    else:
        market = kit.market.rstrip('/')
        inv = httpx.get(market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=30).json()
        units = inv.get('units', []) if isinstance(inv, dict) else inv
        held = set(u.get('unit') for u in units if isinstance(u, dict))
        with open('checkouts.json', encoding='utf-8') as f:
            data = json.load(f)
        idx = _scan_ledger(market)
    newly, unmatched, checked = [], [], 0
    for r in _records(data):
        if r.get('status') != 'issued':
            continue
        checked += 1
        u = r.get('unit')
        if not u or u in held:
            continue
        ev = idx.get(u)
        if ev:
            r.update(status='sold', order=ev['order'], buyer=ev['buyer'], amount=ev['amount'], tx_hash=ev['tx_hash'], evidence_seq=ev['seq'])
            newly.append(r.get('checkout_id') or r.get('id'))
        else:
            unmatched.append(u)
    if newly and not fx:
        with open('checkouts.json.tmp', 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace('checkouts.json.tmp', 'checkouts.json')
    return {'ok': True, 'issued_checked': checked, 'held_units': len(held), 'newly_sold': newly, 'unmatched': sorted(set(unmatched))}
