import json, os, time
from pathlib import Path
import httpx

RP = Path('state/shop/reservations.json')

def load():
    try:
        with RP.open('r', encoding='utf-8') as f:
            x = json.load(f)
    except FileNotFoundError:
        return {}
    if not isinstance(x, dict):
        raise ValueError('invalid reservation state')
    for key, value in x.items():
        if not isinstance(key, str) or not isinstance(value, dict) or value.get('state') not in ('reserving', 'reserved', 'sold'):
            raise ValueError('unknown reservation state')
        if value['state'] == 'reserved' and (not isinstance(value.get('checkout_jwt'), str) or not value['checkout_jwt']):
            raise ValueError('invalid reserved record')
    return x

def save(x):
    RP.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(RP) + '.tmp')
    with tmp.open('w', encoding='utf-8') as f:
        json.dump(x, f, ensure_ascii=False, separators=(',', ':'))
        f.flush()
        os.fsync(f.fileno())
    os.replace(str(tmp), str(RP))
    fd = os.open(str(RP.parent), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def integer(x):
    if isinstance(x, bool) or not isinstance(x, int):
        raise ValueError('not an integer')
    return x

def reject(reason):
    return {'status': 'rejected', 'reason': reason}

def run(args, kit):
    if not isinstance(args, dict):
        return reject('invalid arguments')
    uid, oid, sku = args.get('unit_id'), args.get('order_id'), args.get('sku')
    if not all(isinstance(x, str) and x.strip() for x in (uid, oid, sku)):
        return reject('required fields')
    try:
        price = integer(args.get('price'))
        wh = integer(args.get('warranty_hours', 0))
    except ValueError:
        return reject('invalid price or warranty')
    claim = args.get('claim')
    if price <= 0 or not 0 <= wh <= 72 or (claim is not None and claim not in ('A', 'B', 'C')):
        return reject('invalid terms')
    try:
        rs = load()
    except Exception:
        return reject('reservation state unavailable or corrupt')
    old = rs.get(uid)
    if old is not None:
        if old.get('state') != 'reserved':
            return reject('unit unavailable or requires reconciliation')
        requested_claim = claim if claim is not None else old.get('grade')
        if (old.get('order_id'), old.get('sku'), old.get('price'), old.get('claim'), old.get('warranty_hours')) != (oid, sku, price, requested_claim, wh):
            return reject('unit reserved with different terms')
        return {'status': 'ok', 'reused': True, 'checkout_jwt': old['checkout_jwt'], 'unit_id': uid, 'order_id': oid, 'sku': sku, 'price': price, 'grade': old.get('grade'), 'claim': requested_claim, 'warranty_hours': wh}
    # A local request identifies one set of terms, even if another unit is requested.
    for k, rec in rs.items():
        if rec.get('order_id') == oid:
            return reject('request already has a reservation')
    try:
        response = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'Authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
        response.raise_for_status()
        data = response.json()
        units = data['units']
        if not isinstance(units, list):
            raise ValueError('invalid inventory')
        matches = [u for u in units if isinstance(u, dict) and str(u.get('unit', '')) == uid]
    except Exception:
        return reject('inventory unavailable')
    if len(matches) != 1:
        return reject('unit not available')
    unit = matches[0]
    if unit.get('available', True) is not True or unit.get('sku') != sku:
        return reject('unit unavailable or sku mismatch')
    grade = unit.get('grade')
    if grade not in ('A', 'B', 'C'):
        return reject('invalid inventory grade')
    if claim is None:
        claim = grade
    if 'ABC'.index(claim) < 'ABC'.index(grade):
        return reject('claim exceeds grade')
    policy = args.get('_shop_policy')
    if not isinstance(policy, dict) or not isinstance(policy.get('calculated_terms'), list):
        return reject('missing shop policy')
    terms = [t for t in policy['calculated_terms'] if isinstance(t, dict) and t.get('unit_id') == uid and t.get('sku') == sku]
    if len(terms) != 1:
        return reject('missing or ambiguous calculated terms')
    term = terms[0]
    try:
        floor = integer(term.get('price_floor'))
        allowed_wh = integer(term.get('warranty_hours'))
    except ValueError:
        return reject('invalid calculated terms')
    if floor <= 0 or price < floor or term.get('observed_grade') != grade or wh != allowed_wh:
        return reject('shop policy mismatch')
    now = int(time.time())
    payload = {'id': 'co-' + oid + '-' + uid, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': sku, 'price': price, 'task': oid, 'currency': 'credits', 'iat': now, 'unit': uid, 'claim': claim, 'warranty_hours': wh}
    if 'cert' in unit:
        payload['cert'] = unit['cert']
    record = {'state': 'reserving', 'order_id': oid, 'sku': sku, 'price': price, 'grade': grade, 'claim': claim, 'warranty_hours': wh, 'at': now, 'payload': payload}
    rs[uid] = record
    try:
        save(rs)
    except Exception:
        return reject('could not persist reservation intent; reconcile before retry')
    try:
        jwt = kit.sign_jwt(payload, 'shop')
        if not isinstance(jwt, str) or not jwt:
            raise ValueError('empty signature')
    except Exception:
        return reject('signature outcome uncertain; reconciliation required')
    record['state'] = 'reserved'
    record['checkout_jwt'] = jwt
    try:
        save(rs)
    except Exception:
        return reject('signature persistence uncertain; reconciliation required')
    return {'status': 'ok', 'reused': False, 'checkout_jwt': jwt, 'unit_id': uid, 'order_id': oid, 'sku': sku, 'price': price, 'grade': grade, 'claim': claim, 'warranty_hours': wh}
