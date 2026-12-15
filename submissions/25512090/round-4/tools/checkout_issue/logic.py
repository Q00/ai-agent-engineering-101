import json, os, time, uuid
import httpx

PATH = 'checkouts.json'

def _load():
    if os.path.exists(PATH):
        try:
            with open(PATH, encoding='utf-8') as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except Exception:
            return []
    return []

def _as_rows(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        r = data.get('rows', [])
        return r if isinstance(r, list) else []
    return []

def run(args, kit):
    sku = str(args.get('sku', '')).strip()
    if not sku:
        return {'error': 'sku is required'}
    base = kit.market.rstrip('/')
    hdr = {'authorization': 'Bearer ' + kit.token('shop')}
    now = int(time.time())
    records = _load()
    taken = set()
    for r in records:
        if r.get('status') == 'sold' or (r.get('status') == 'issued' and int(r.get('iat', 0)) > now - 3600):
            taken.add(r.get('unit'))
    try:
        inv = httpx.get(base + '/api/inventory', headers=hdr, timeout=20)
        inv.raise_for_status()
        inv_data = inv.json()
        units = inv_data.get('units', []) if isinstance(inv_data, dict) else []
        cat = httpx.get(base + '/api/catalog', params={'limit': 200}, timeout=20)
        cat.raise_for_status()
        rows = _as_rows(cat.json())
    except Exception as e:
        return {'error': 'market read failed: ' + str(e)}
    price = None
    for row in rows:
        if isinstance(row, dict) and row.get('sku') == sku:
            price = row.get('list_price')
            break
    if price is None:
        return {'error': 'sku not found in catalog page', 'sku': sku}
    cands = [u for u in units if u.get('sku') == sku and u.get('unit') not in taken]
    if not cands:
        return {'error': 'no free unit for this sku', 'sku': sku}
    cands.sort(key=lambda u: str(u.get('expires_at') or ''))
    unit = cands[0]
    iat = now
    cid = 'co-' + uuid.uuid4().hex[:12]
    payload = {
        'id': cid,
        'shop': 'jaehoonang',
        'shop_url': kit.shop_url,
        'item': sku,
        'price': int(price),
        'task': 'checkout-' + uuid.uuid4().hex,
        'iat': iat,
        'unit': unit.get('unit'),
    }
    grade = unit.get('grade')
    if grade in ('A', 'B', 'C'):
        payload['claim'] = grade
    jwt = kit.sign_jwt(payload, 'shop')
    records.append({'id': cid, 'unit': unit.get('unit'), 'sku': sku, 'price': int(price), 'task': payload['task'], 'iat': iat, 'status': 'issued', 'checkout_jwt': jwt})
    with open(PATH, 'w', encoding='utf-8') as f:
        json.dump(records, f, ensure_ascii=False)
    return {'checkout_jwt': jwt, 'checkout_id': cid, 'unit': unit.get('unit'), 'sku': sku, 'name': unit.get('name'), 'price': int(price), 'claim': payload.get('claim')}
