import json, os, httpx

ROWS = {
    'G08f8a849': {'A': (18300, 18300), 'B': (17900, 17900), 'C': (12500, 12500)},
    'G02f9f99c': {'A': (11000, 11000), 'B': (9405, 9405), 'C': (7800, 6900)},
    'G045659e8': {'A': (9380, 9380), 'B': (8637, 8637), 'C': (3900, 3600)},
    'G0204e10d': {'C': (3400, 2900)},
    'G15877e57': {'C': (818, 695)},
}


def floor_of(ask):
    return (ask * 1) // 100 + 510


def load_inventory(kit):
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15)
    except Exception as e:
        return None, 'network: %s' % e
    if r.status_code != 200:
        return None, 'status %s: %s' % (r.status_code, r.text[:200])
    try:
        body = r.json()
    except Exception as e:
        return None, 'bad json: %s' % e
    units = body.get('units') if isinstance(body, dict) else body
    if units is None and isinstance(body, dict):
        units = body.get('inventory') or body.get('items')
    if not isinstance(units, list):
        return None, 'no units list in inventory body'
    return units, None


def load_existing():
    try:
        with open('prices.json', 'rb') as f:
            raw = f.read()
    except FileNotFoundError:
        return None, 'missing'
    except Exception as e:
        return None, 'unreadable: %s' % e
    try:
        d = json.loads(raw.decode('utf-8'))
    except Exception as e:
        return raw, 'corrupt: %s' % e
    if not isinstance(d, dict) or not isinstance(d.get('by_sku'), dict) or not isinstance(d.get('by_sku_grade'), dict) or not d.get('by_sku_grade'):
        return raw, 'no by_sku/by_sku_grade'
    return raw, None


def write_book(book, old_raw=None):
    if old_raw is not None:
        with open('prices.json.bak', 'wb') as f:
            f.write(old_raw)
    with open('prices.json.tmp', 'w', encoding='utf-8') as f:
        json.dump(book, f, ensure_ascii=False, indent=1)
    os.replace('prices.json.tmp', 'prices.json')


def build(units):
    bsg = {}
    rows = 0
    for sku, grades in ROWS.items():
        bsg[sku] = {}
        for g, (ask, hm) in grades.items():
            bsg[sku][g] = {'ask': ask, 'haggle_min': hm}
            rows += 1
    by_sku = {}
    n = 0
    skipped = 0
    for u in units or []:
        if not isinstance(u, dict):
            skipped += 1
            continue
        sku = u.get('sku')
        g = u.get('grade')
        uid = u.get('id') or u.get('unit')
        if not uid or sku not in ROWS or g not in ROWS[sku]:
            skipped += 1
            continue
        ask, hm = ROWS[sku][g]
        by_sku.setdefault(sku, {})[uid] = {'ask': ask, 'floor': floor_of(ask), 'haggle_min': hm, 'grade': g}
        n += 1
    return {'by_sku_grade': bsg, 'by_sku': by_sku}, rows, n, skipped


def run(args, kit):
    old_raw, why = load_existing()
    if why is None:
        return {'ok': True, 'written': False, 'reason': 'book valid'}
    units, err = load_inventory(kit)
    if err is not None:
        return {'ok': False, 'written': False, 'reason': why, 'inventory_ok': False, 'inventory_error': err}
    book, rows, n, skipped = build(units)
    try:
        write_book(book, old_raw)
    except Exception as e:
        return {'ok': False, 'written': False, 'rows': rows, 'units': n, 'error': 'write: %s' % e}
    return {'ok': True, 'written': True, 'reason': why, 'rows': rows, 'units': n, 'skipped_units': skipped, 'inventory_ok': True, 'inventory_error': None, 'backup': old_raw is not None}
