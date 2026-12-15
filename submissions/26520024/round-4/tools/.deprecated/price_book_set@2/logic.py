import json, math
import httpx

def _floor(cost, ask):
    return cost + int(ask * 0.01) + 210 + math.ceil(0.15 * cost)

def run(args, kit):
    asks = args.get('asks')
    if not isinstance(asks, dict) or not asks:
        return {'ok': False, 'error': 'asks must be a non-empty dict'}
    gasks = args.get('grade_asks') or {}
    if kit.testing and args.get('_inv') is not None:
        inv = args['_inv']
    else:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=30)
        if r.status_code != 200:
            return {'ok': False, 'error': 'inventory %s' % r.status_code}
        inv = r.json()
    units = inv.get('units') or inv.get('items') or []
    by = {}
    for u in units:
        sku = u.get('sku') or u.get('item')
        if sku:
            by.setdefault(sku, []).append(u)
    book = {}
    missing = []
    for sku, us in by.items():
        grades = {}
        for u in us:
            g = u.get('grade') or u.get('grade_now') or 'B'
            grades.setdefault(g, []).append(u)
        by_grade = {}
        for g, gu in grades.items():
            base = (gasks.get(sku) or {}).get(g, asks.get(sku))
            costs = [u.get('cost') for u in gu if isinstance(u.get('cost'), (int, float))]
            if base is None or not costs:
                missing.append({'sku': sku, 'grade': g})
                continue
            fl = max(_floor(c, base) for c in costs)
            ask = max(int(base), math.ceil(fl * 1.03))
            by_grade[g] = {'ask': ask, 'floor': fl}
        if not by_grade:
            continue
        order = {'A': 0, 'B': 1, 'C': 2}
        g0 = sorted(by_grade, key=lambda x: order.get(x, 3))[0]
        first = grades[g0][0]
        book[sku] = {'ask': by_grade[g0]['ask'], 'floor': by_grade[g0]['floor'], 'cost': first.get('cost'), 'list': first.get('list_price'), 'grade_now': g0, 'by_grade': by_grade}
    with open('prices.json', 'w') as f:
        json.dump(book, f, ensure_ascii=False)
    return {'ok': True, 'written': len(book), 'skus': list(book), 'missing': missing, 'asks': {k: v['ask'] for k, v in book.items()}}
