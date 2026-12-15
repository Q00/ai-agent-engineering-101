import base64, hashlib, json, time, uuid
import httpx


def _walk_units(x, out):
    if isinstance(x, dict):
        u = x.get('unit')
        if isinstance(u, str) and x.get('sku'):
            out.append(x)
        for v in x.values():
            _walk_units(v, out)
    elif isinstance(x, list):
        for v in x:
            _walk_units(v, out)


def _b64u(b):
    return base64.urlsafe_b64encode(b).decode().rstrip('=')


def run(args, kit):
    sku = args.get('sku')
    grade = (args.get('grade') or '').upper()
    price = args.get('price')
    if not sku or grade not in ('A', 'B', 'C'):
        return {'ok': False, 'error': 'bad_args', 'args': args}
    if not isinstance(price, int) or price <= 0:
        return {'ok': False, 'error': 'bad_price'}
    task = args.get('task') or ('task-' + uuid.uuid4().hex[:12])

    units = args.get('inventory_units')
    if units is None:
        headers = {'authorization': 'Bearer ' + kit.token('shop')}
        with httpx.Client(timeout=30) as c:
            r = c.get(kit.market + '/api/inventory', headers=headers)
        if r.status_code != 200:
            return {'ok': False, 'error': 'inventory_http', 'status': r.status_code}
        units = []
        _walk_units(r.json(), units)

    cands = [u for u in units if u.get('sku') == sku]
    if args.get('unit'):
        cands = [u for u in cands if u.get('unit') == args['unit']]
    if not cands:
        return {'ok': False, 'error': 'no_unit', 'sku': sku}
    graded = [u for u in cands if (u.get('grade') or grade) == grade]
    use = graded or cands
    use.sort(key=lambda u: u.get('remaining_shelf_seconds') or u.get('expires_at') or 10 ** 9)
    item = use[0]
    unit = item['unit']
    cert = item.get('cert') or item.get('certificate') or item.get('unit_cert')

    payload = {
        'id': 'checkout-' + uuid.uuid4().hex,
        'shop': getattr(kit, 'name', 'dariaklt'),
        'shop_url': getattr(kit, 'shop_url', ''),
        'item': sku,
        'price': price,
        'task': task,
        'currency': 'credits',
        'iat': int(time.time()),
        'unit': unit,
        'claim': (item.get('grade') or grade),
    }
    if cert:
        payload['cert'] = cert
    try:
        jwt = kit.sign_jwt(payload, 'shop')
    except Exception as e:
        return {'ok': False, 'error': 'sign_failed', 'detail': str(e)}
    if not jwt or 'placeholder' in str(jwt):
        return {'ok': False, 'error': 'placeholder_jwt', 'jwt': str(jwt)[:80]}
    parts = str(jwt).split('.')
    if len(parts) != 3:
        return {'ok': False, 'error': 'bad_jwt_shape', 'parts': len(parts), 'jwt': str(jwt)[:120]}
    h = _b64u(hashlib.sha256(str(jwt).encode()).digest())
    return {'ok': True, 'checkout_jwt': jwt, 'checkout_hash': h, 'unit': unit, 'price': price,
            'grade': payload['claim'], 'sku': sku, 'task': task,
            'remaining_shelf_seconds': item.get('remaining_shelf_seconds'), 'had_cert': bool(cert)}
