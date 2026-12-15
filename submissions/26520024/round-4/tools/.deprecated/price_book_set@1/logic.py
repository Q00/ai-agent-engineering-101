import json, math
import httpx

ASKS = {'G09f9e9c3': 19400, 'G03bd535e': 18300, 'G0213a185': 16900, 'G0011e806': 18600, 'G1243f9e5': 11900}
RANK = {'A': 0, 'B': 1, 'C': 2}


def _base(sku, name, grade):
    if '휴지통' in name:
        return 18900 if grade == 'A' else 15900
    return ASKS.get(sku)


def run(args, kit):
    h = {'authorization': 'Bearer ' + str(kit.token('shop'))}
    try:
        r = httpx.get(kit.market + '/api/inventory', headers=h, timeout=10)
    except Exception as ex:
        return {'ok': False, 'error': str(ex)[:100]}
    if r.status_code != 200:
        return {'ok': False, 'error': 'inventory status ' + str(r.status_code)}
    body = r.json()
    if isinstance(body, list):
        rows = body
    else:
        rows = body.get('units') or body.get('inventory') or body.get('items') or []
    by = {}
    for u in rows:
        if not isinstance(u, dict):
            continue
        sku = str(u.get('sku') or '')
        st = str(u.get('status') or '').lower()
        if not sku or 'sold' in st or 'expired' in st:
            continue
        g = str(u.get('grade') or '').upper()
        if g not in RANK:
            continue
        e = by.setdefault(sku, {'name': str(u.get('name') or ''), 'grade': g, 'cost': 0, 'list': 0})
        if RANK[g] < RANK[e['grade']]:
            e['grade'] = g
        c = int(float(u.get('cost') or u.get('cost_per_unit') or u.get('paid') or 0))
        lp = int(float(u.get('list_price') or 0))
        e['cost'] = max(e['cost'], c)
        e['list'] = max(e['list'], lp)
    out = {}
    missing = []
    for sku, e in by.items():
        base = _base(sku, e['name'], e['grade'])
        if base is None or e['cost'] <= 0:
            missing.append(sku)
            continue
        cost = e['cost']
        fl = cost + int(math.floor(base * 0.01)) + 210 + int(math.ceil(0.15 * cost))
        ask = max(base, int(math.ceil(fl * 1.03)))
        out[sku] = {'ask': ask, 'floor': fl, 'cost': cost, 'list': e['list'], 'grade_now': e['grade']}
    with open('prices.json', 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False)
    return {'ok': True, 'written': len(out), 'skus': sorted(out), 'missing': missing}
