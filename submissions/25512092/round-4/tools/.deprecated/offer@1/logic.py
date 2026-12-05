import json, math, time, httpx


def floor_of(cost):
    return math.ceil((float(cost) * 1.1 + 210) / 0.99)


def units(a, k):
    if k.testing and '_inventory' in a:
        return a['_inventory']
    r = httpx.get(k.market + '/api/inventory', headers={'authorization': 'Bearer ' + k.token('shop')}, timeout=15)
    return r.json().get('units', [])


def run(a, k):
    key = str(a.get('customer_key') or '').strip()
    sku = str(a.get('sku') or '').strip()
    try:
        price = int(a.get('price'))
    except (TypeError, ValueError):
        return {'ok': False, 'error': 'price must be an integer'}
    if not key or not sku:
        return {'ok': False, 'error': 'customer_key and sku are required'}
    us = [u for u in units(a, k) if u.get('sku') == sku and u.get('cost') is not None]
    if not us:
        return {'ok': False, 'error': 'no unit of this sku in stock'}
    floor = floor_of(max(float(u['cost']) for u in us))
    if price < floor:
        return {'ok': False, 'floor': floor, 'error': 'price below floor'}
    path = 'test_state.json' if k.testing else 'handler_state.json'
    try:
        with open(path, encoding='utf-8') as f:
            st = json.load(f)
    except Exception:
        st = {}
    if not isinstance(st, dict):
        st = {}
    if not isinstance(st.get('offers'), dict):
        st['offers'] = {}
    st['offers'][key] = {'sku': sku, 'price': price, 'ts': int(time.time())}
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(st, f, ensure_ascii=False)
    return {'ok': True, 'sku': sku, 'price': price, 'floor': floor}
