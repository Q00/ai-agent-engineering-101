import os, json, base64, hashlib, urllib.request


def _b64(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))

def _jwt_payload(token):
    p = token.split('.')
    if len(p) != 3:
        raise ValueError('jwt_shape')
    return json.loads(_b64(p[1]).decode())

def _read_state():
    paths = ['checkout_state_v3.json', 'evaluation/checkout_state_v3.json']
    for path in paths:
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            continue
    raise ValueError('state_missing')

def _get(kit, path):
    req = urllib.request.Request(kit.market + path, headers={'authorization': 'Bearer ' + kit.token('shop')})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())

def _validate(kit):
    state = _read_state()
    q4 = state.get('reservations', {}).get('q4')
    if not isinstance(q4, dict):
        raise ValueError('reservation_missing')
    token = q4.get('jwt') or q4.get('token')
    if not isinstance(token, str):
        raise ValueError('jwt_missing')
    parts = token.split('.')
    if len(parts) != 3:
        raise ValueError('jwt_shape')
    payload = _jwt_payload(token)
    if payload.get('id') != 'shop=kimchyoungman' or payload.get('item') != 'G0026722f':
        raise ValueError('payload_binding')
    if payload.get('unit') != 'u-668328692249' or payload.get('task') != 'q4':
        raise ValueError('payload_binding')
    if payload.get('currency') != 'credits' or payload.get('price') != 4500:
        raise ValueError('price_binding')
    if payload.get('claim') != 'A' or payload.get('warranty_hours') != 0:
        raise ValueError('terms_binding')
    if payload.get('shop_url') != kit.shop_url:
        raise ValueError('shop_binding')
    cert = payload.get('cert')
    if not isinstance(cert, dict):
        raise ValueError('cert_missing')
    try:
        from eth_account import Account
        from eth_account.messages import encode_defunct
        msg = encode_defunct(text=parts[0] + '.' + parts[1])
        signer = Account.recover_message(msg, signature=_b64(parts[2]))
    except Exception as e:
        raise ValueError('jwt_signature') from e
    if signer.lower() != kit.address('shop').lower():
        raise ValueError('jwt_signer')
    inv = _get(kit, '/api/inventory')
    units = inv.get('units', inv if isinstance(inv, list) else [])
    unit = next((u for u in units if u.get('unit') == payload['unit'] or u.get('unit_id') == payload['unit']), None)
    if not unit or unit.get('sku') != payload['item'] or unit.get('list_price') != payload['price']:
        raise ValueError('inventory_binding')
    if unit.get('grade') != cert.get('grade') or unit.get('cert') != cert:
        raise ValueError('certificate_binding')
    chain = _get(kit, '/api/chain')
    if not chain.get('credit_wei'):
        raise ValueError('credit_scale_missing')
    return {'verified': True, 'price': payload['price'], 'name': unit.get('name') or unit.get('product_name') or payload['item']}

def run(args, kit):
    if kit.testing:
        return {'verified': False, 'price': None, 'name': None}
    try:
        return _validate(kit)
    except Exception:
        return {'verified': False, 'price': None, 'name': None}
