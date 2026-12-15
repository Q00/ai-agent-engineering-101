import base64, json, os, re
import httpx

SKU_RE = re.compile(r'^G[0-9a-f]{8}$')


def b64url_json(part):
    s = part.strip()
    s += '=' * (-len(s) % 4)
    return json.loads(base64.urlsafe_b64decode(s.encode('ascii')).decode('utf-8'))


def load_offers_log():
    p = 'offers_log.json'
    if not os.path.exists(p):
        return None
    with open(p, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_inventory(kit):
    r = httpx.get(kit.market.rstrip('/') + '/api/inventory',
                  headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=10)
    if r.status_code != 200:
        return {'_error': 'inventory HTTP %s: %s' % (r.status_code, r.text[:200])}
    return r.json()


def _entries(log):
    if isinstance(log, list):
        return log
    if isinstance(log, dict):
        for k in ('offers', 'entries', 'log', 'items'):
            if isinstance(log.get(k), list):
                return log[k]
        return list(log.values())
    return []


def newest_jwt(log):
    for e in reversed(_entries(log)):
        if not isinstance(e, dict):
            continue
        j = e.get('checkout_jwt')
        if not j and isinstance(e.get('data'), dict):
            j = e['data'].get('checkout_jwt')
        if isinstance(j, str) and j.count('.') == 2:
            return j
    return None


def _units(inv):
    if not isinstance(inv, dict):
        return []
    u = inv.get('units')
    if u is None and isinstance(inv.get('data'), dict):
        u = inv['data'].get('units')
    return u if isinstance(u, list) else []


def _is_int(x):
    return type(x) is int


def inspect(token, kit, inv):
    parts = token.strip().split('.')
    if len(parts) != 3:
        return {'ok': False, 'error': 'jwt must have 3 parts, got %d' % len(parts)}
    header = b64url_json(parts[0])
    payload = b64url_json(parts[1])
    if not isinstance(payload, dict):
        return {'ok': False, 'error': 'payload is not an object', 'header': header}
    inv_err = inv.get('_error') if isinstance(inv, dict) else 'inventory not an object'
    unit_rec = None
    for u in _units(inv):
        if isinstance(u, dict) and payload.get('unit') is not None and (u.get('unit') == payload.get('unit') or u.get('id') == payload.get('unit')):
            unit_rec = u
            break
    item = payload.get('item')
    claim = payload.get('claim')
    wh = payload.get('warranty_hours')
    checks = {
        'header_alg': isinstance(header, dict) and header.get('alg') == 'EIP191',
        'item_sku': isinstance(item, str) and bool(SKU_RE.match(item)),
        'price_int': _is_int(payload.get('price')),
        'task_str': isinstance(payload.get('task'), str) and payload.get('task') != '',
        'id_str': isinstance(payload.get('id'), str) and payload.get('id') != '',
        'currency_credits': payload.get('currency') == 'credits',
        'iat_int': _is_int(payload.get('iat')),
        'unit_in_stock': unit_rec is not None and unit_rec.get('sku') == item,
        'shop_name': payload.get('shop') == kit.name,
        'shop_url': payload.get('shop_url') == kit.shop_url,
        'claim_grade': claim in ('A', 'B', 'C') and unit_rec is not None and unit_rec.get('grade') == claim,
        'warranty_hours': _is_int(wh) and 0 <= wh <= 72,
    }
    failed = [k for k, v in checks.items() if not v]
    out = {'ok': not failed, 'failed': failed, 'checks': checks, 'header': header, 'payload': payload,
           'unit_found': None if unit_rec is None else {'sku': unit_rec.get('sku'), 'grade': unit_rec.get('grade')}}
    if inv_err:
        out['inventory_error'] = str(inv_err)[:300]
    return out


def run(args, kit):
    try:
        args = args or {}
        token = args.get('jwt')
        source = 'args'
        if not token:
            source = 'offers_log.json'
            try:
                token = newest_jwt(load_offers_log())
            except Exception as e:
                return {'ok': False, 'error': 'offers_log.json unreadable: %s' % e}
        if not isinstance(token, str) or not token:
            return {'ok': False, 'error': 'no jwt'}
        try:
            inv = load_inventory(kit)
        except Exception as e:
            inv = {'_error': 'inventory: %s' % e}
        res = inspect(token, kit, inv)
        res['source'] = source
        return res
    except Exception as e:
        return {'ok': False, 'error': '%s: %s' % (type(e).__name__, e)}
