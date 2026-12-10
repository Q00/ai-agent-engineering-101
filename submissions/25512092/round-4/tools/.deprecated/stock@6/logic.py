import json
import math
import time
import httpx

FRESH = ['채소', '야채', '나물', '계란', '곡물', '생수', '김치', '과일', '생선', '두부']


def run(a, k):
    words = str(a.get('query') or '').split()
    path = 'test_state.json' if k.testing else 'handler_state.json'
    try:
        res = json.load(open(path, encoding='utf-8'))['reserved']
    except Exception:
        res = {}
    supplied = k.testing and '_inventory' in a
    if supplied:
        units = a['_inventory']
    else:
        head = {'authorization': 'Bearer ' + k.token('shop')}
        units = httpx.get(k.market + '/api/inventory', headers=head, timeout=15).json()['units']
    top = {}
    for u in units:
        top[u.get('sku')] = max(top.get(u.get('sku'), 0), float(u.get('cost') or 0))
    now = time.time()
    rows = {}
    for u in units:
        r = res.get(u.get('unit'))
        if not supplied and isinstance(r, dict) and r.get('until', 0) > now:
            continue
        name = str(u.get('name', ''))
        text = name + ' ' + str(u.get('category', ''))
        if words and not any(w in text for w in words):
            continue
        key = (u.get('sku'), str(u.get('grade') or '?'))
        if key not in rows:
            rows[key] = [name[:30], 0, float(u.get('list_price') or 0), any(w in text for w in FRESH)]
        rows[key][1] += 1
    lines = ['sku|name|grade|count|floor|list|price']
    for (sku, grade), g in rows.items():
        floor = math.ceil((top[sku] * 1.1 + 210) / 0.99)
        price = floor * 1.05
        if g[3]:
            price = {'A': g[2] * 0.8, 'B': g[2] * 0.75}.get(grade, floor)
        price = max(floor, round(price))
        lines.append(f'{sku}|{g[0]}|{grade}|{g[1]}|{floor}|{round(g[2])}|{price}')
    return {'count': len(rows), 'stock': '\n'.join(lines)[:4000]}
