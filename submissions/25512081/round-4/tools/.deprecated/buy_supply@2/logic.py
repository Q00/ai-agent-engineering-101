import httpx, time

def _units(q):
    out = []
    for k in ('units', 'items', 'lots'):
        v = q.get(k)
        if isinstance(v, list):
            out.extend([x for x in v if isinstance(x, dict)])
    return out

def _hours_left(u, now):
    if u.get('shelf_hours') is not None:
        return float(u.get('shelf_hours') or 0)
    exp = u.get('expires_at')
    if exp is None:
        return None
    return (float(exp) - now) / 3600.0

def run(args, kit):
    sku = args.get('sku')
    qty = int(args.get('qty', 1))
    max_total = args.get('max_total')
    if not sku or qty < 1 or qty > 20:
        return {'error': 'need sku and qty 1-20'}
    if max_total is None:
        return {'error': 'max_total required'}
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.post(kit.market + '/api/supply', json={'sku': sku, 'qty': qty}, headers=h, timeout=30)
    try:
        q = r.json()
    except Exception:
        return {'status': r.status_code, 'text': r.text[:2000]}
    if r.status_code != 402:
        return {'status': r.status_code, 'body': q}
    total = q.get('total')
    if total is None or total > max_total:
        return {'refused': 'quote total above max_total', 'quote': q}
    now = time.time()
    units = _units(q)
    if not units:
        return {'refused': 'quote shows no units with expiry; not paying', 'quote': q}
    for u in units:
        left = _hours_left(u, now)
        if left is None or left < 240:
            return {'refused': 'unit shelf life under 240h or unknown; not paying', 'unit': u}
    pay = q.get('pay') or {}
    txh = kit.pay(pay.get('to'), pay.get('wei'), pay.get('data'), role='shop')
    r2 = httpx.post(kit.market + '/api/supply', json={'quote': q.get('quote'), 'tx_hash': txh}, headers=h, timeout=60)
    try:
        body = r2.json()
    except Exception:
        body = r2.text[:3000]
    return {'status': r2.status_code, 'tx_hash': txh, 'body': body}
