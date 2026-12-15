import httpx, time

def run(args, kit):
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    now = time.time()
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=25)
    r.raise_for_status()
    data = r.json()
    groups = {}
    big_units = []
    big_cost = 0
    for u in data.get('units', []):
        sku = u['sku']
        cost = int(u.get('cost', 0) or 0)
        item = groups.setdefault(sku, {
            'name': u.get('name'), 'count': 0, 'cost': 0, 'grades': {},
            'min_hours': None, 'fresh': 0, 'fresh_cost': 0,
            'fresh_units': [], 'big_units': 0, 'big_cost': 0
        })
        item['count'] += 1
        item['cost'] += cost
        grade = u.get('grade')
        item['grades'][grade] = item['grades'].get(grade, 0) + 1
        expiry = u.get('expires_at')
        hours = (float(expiry) - now) / 3600 if expiry is not None else None
        if hours is not None:
            item['min_hours'] = round(min(item['min_hours'], hours) if item['min_hours'] is not None else hours, 1)
        is_big = cost >= 60000
        if is_big:
            item['big_units'] += 1
            item['big_cost'] += cost
            big_cost += cost
            big_units.append({'sku': sku, 'name': u.get('name'), 'grade': grade, 'cost': cost, 'hours': round(hours, 1) if hours is not None else None})
        elif grade in ('A', 'B') and (hours is None or hours >= 24):
            item['fresh'] += 1
            item['fresh_cost'] += cost
            item['fresh_units'].append({'grade': grade, 'hours': round(hours, 1) if hours is not None else None, 'cost': cost})
    return {
        'balance': data.get('balance'),
        'storage_due': data.get('storage_due_with_next_lot'),
        'total_cost': sum(x['cost'] for x in groups.values()),
        'fresh_cost': sum(x['fresh_cost'] for x in groups.values()),
        'big_cost': big_cost,
        'big_units': big_units,
        'items': groups
    }
