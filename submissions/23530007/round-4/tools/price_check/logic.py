import json, time, httpx

def run(args, kit):
    sku = (args or {}).get('sku') or 'G53c53244'
    n = int((args or {}).get('n') or 8)
    ns = {}
    exec(open('tools/a2a_price/logic.py', encoding='utf-8').read(), ns)
    try:
        P = json.load(open('ops/params.json', encoding='utf-8'))
    except Exception:
        P = {}
    try:
        shelf = json.load(open('state/a2a_shelf.json', encoding='utf-8'))
        shelf = shelf.get('m', shelf) if isinstance(shelf, dict) else {}
    except Exception:
        shelf = {}
    units = []
    if kit.testing:
        inv = {'units': [{'unit': 'u1', 'sku': sku, 'list_price': 10000, 'cost': 7000, 'grade': 'A', 'kind': 'food', 'expires_at': time.time() + 30 * 86400}]}
    else:
        inv = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20).json()
    now = time.time()
    for u in inv.get('units', []):
        if u.get('sku') != sku:
            continue
        q0 = ns['pr_quote'](u, shelf, 0, P, now)
        q1 = ns['pr_quote'](u, shelf, 1, P, now)
        lp = int(u.get('list_price') or 0) or 1
        units.append({'unit': str(u.get('unit'))[-6:], 'g': u.get('grade'), 'lp': lp, 'cost': u.get('cost'), 'c/l': round(float(u.get('cost') or 0) / lp, 3), 'p0': q0['price'], 'p0/l': round(q0['price'] / lp, 3), 'p1': q1['price'], 'floor': q0['floor'], 'match': q0['match'], 'left_h': q0['left_h'], 'sup': u.get('supplied_at')})
    offs = []
    try:
        for line in open('state/offers.jsonl', encoding='utf-8'):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if isinstance(r, dict) and r.get('sku') == sku:
                offs.append({k: r.get(k) for k in ('t', 'who', 'arm', 'price', 'cost', 'list', 'match')})
    except Exception:
        pass
    return {'sku': sku, 'units': units[:10], 'offers': offs[-n:]}
