import json, re, base64, os
import httpx
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

SKU_RE = re.compile(r'^G[0-9a-f]{8}$')
WINDOW = 3 * 3600


def _read_json(path):
    try:
        if not os.path.exists(path):
            return None
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def load_checkouts():
    return _read_json('checkouts.json')


def load_reservations():
    return _read_json('reservations.json')


def _num(v):
    try:
        if v is None or isinstance(v, bool):
            return None
        return float(v)
    except Exception:
        return None


def decode_jwt_payload(tok):
    try:
        parts = str(tok).split('.')
        if len(parts) < 2:
            return None
        p = parts[1]
        p += '=' * (-len(p) % 4)
        d = json.loads(base64.urlsafe_b64decode(p.encode()).decode('utf-8'))
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def _find_jwt(rec):
    if isinstance(rec, str):
        return rec
    if not isinstance(rec, dict):
        return None
    for k in ('checkout_jwt', 'jwt', 'token', 'checkout'):
        v = rec.get(k)
        if isinstance(v, str) and v.count('.') == 2:
            return v
    d = rec.get('data')
    if isinstance(d, dict):
        return _find_jwt(d)
    return None


def normalize_records(raw):
    out = []
    if isinstance(raw, dict):
        lst = raw.get('checkouts') or raw.get('items') or raw.get('records')
        if isinstance(lst, list):
            raw = lst
        else:
            raw = [dict(v, id=v.get('id', k)) if isinstance(v, dict) else {'id': k, 'checkout_jwt': v} for k, v in raw.items()]
    if not isinstance(raw, list):
        return out
    for i, r in enumerate(raw):
        if isinstance(r, str):
            r = {'checkout_jwt': r}
        if isinstance(r, dict):
            out.append(r)
    return out


def normalize_reservations(raw):
    res = {}
    if isinstance(raw, dict):
        src = raw.get('reservations') if isinstance(raw.get('reservations'), (dict, list)) else raw
        if isinstance(src, dict):
            for u, v in src.items():
                res[str(u)] = v if isinstance(v, dict) else {'checkout_id': v}
            return res
        raw = src
    if isinstance(raw, list):
        for v in raw:
            if isinstance(v, dict) and v.get('unit'):
                res[str(v['unit'])] = v
    return res


def _get(url, headers=None):
    try:
        r = httpx.get(url, headers=headers or {}, timeout=8)
        return r
    except Exception as e:
        return e


def market_now(base, errors):
    r = _get(base + '/api/restock')
    if isinstance(r, Exception):
        errors.append('restock: %s' % r)
        return None, None
    try:
        if r.status_code == 200:
            n = _num((r.json() or {}).get('now'))
            if n:
                return int(n), 'restock'
        else:
            errors.append('restock status %s' % r.status_code)
    except Exception as e:
        errors.append('restock body: %s' % e)
    try:
        d = r.headers.get('date')
        if d:
            return int(parsedate_to_datetime(d).timestamp()), 'date_header'
    except Exception:
        pass
    return None, None


def load_inventory_units(base, kit, errors):
    try:
        tok = kit.token('shop')
    except Exception as e:
        errors.append('token: %s' % e)
        return None
    r = _get(base + '/api/inventory', {'authorization': 'Bearer %s' % tok})
    if isinstance(r, Exception):
        errors.append('inventory: %s' % r)
        return None
    if r.status_code != 200:
        errors.append('inventory status %s' % r.status_code)
        return None
    try:
        body = r.json()
    except Exception:
        errors.append('inventory not json')
        return None
    lst = body if isinstance(body, list) else (body.get('units') or body.get('items') or body.get('inventory') or [])
    ids = set()
    if isinstance(lst, list):
        for u in lst:
            if isinstance(u, dict):
                v = u.get('unit') or u.get('id') or u.get('unit_id')
                if v:
                    ids.add(str(v))
            elif isinstance(u, str):
                ids.add(u)
    return ids


def load_settles(base, errors):
    r = _get(base + '/api/ledger?after=-2000')
    if isinstance(r, Exception):
        errors.append('ledger: %s' % r)
        return None
    if r.status_code != 200:
        errors.append('ledger status %s' % r.status_code)
        return None
    try:
        body = r.json()
    except Exception:
        errors.append('ledger not json')
        return None
    lst = body if isinstance(body, list) else (body.get('entries') or body.get('ledger') or body.get('items') or [])
    out = {}
    for e in lst if isinstance(lst, list) else []:
        if not isinstance(e, dict) or e.get('kind') != 'settle':
            continue
        d = e.get('data') if isinstance(e.get('data'), dict) else {}
        u = d.get('unit') or e.get('unit')
        if u:
            out[str(u)] = e.get('seq')
    return out


def _host(u):
    try:
        return (urlparse(str(u)).hostname or '').lower()
    except Exception:
        return ''


def _expiry(rec, payload, resv):
    for src in (resv or {}, payload or {}, rec or {}):
        for k in ('expires', 'exp', 'expiry', 'expires_at'):
            n = _num(src.get(k))
            if n:
                return n
    return None


def check_payload(payload, rec, resv, now, our_name, our_host, stock):
    flags = []
    p = payload or {}
    item = p.get('item')
    if not (isinstance(item, str) and SKU_RE.match(item)):
        flags.append('item_not_sku')
    if type(p.get('price')) is not int:
        flags.append('price_not_int')
    t = p.get('task')
    if not (isinstance(t, str) and t.strip()):
        flags.append('task_missing')
    unit = p.get('unit')
    if not unit:
        flags.append('unit_missing')
    elif stock is not None and str(unit) not in stock:
        flags.append('unit_not_in_stock')
    exp = _expiry(rec, p, resv)
    if exp and now and exp < now:
        flags.append('unit_expired')
    iat = _num(p.get('iat'))
    sign_now = None
    for k in ('market_now', 'signed_market_now', 'now_at_sign', 'now'):
        sign_now = _num((rec or {}).get(k))
        if sign_now:
            break
    if iat and sign_now and abs(iat - sign_now) > 300:
        flags.append('iat_skew')
    if our_name and p.get('shop') != our_name:
        flags.append('shop_mismatch')
    if our_host and _host(p.get('shop_url')) != our_host:
        flags.append('shop_url_stale')
    return flags


def _rec_time(rec, payload):
    for src in (payload or {}, rec or {}):
        for k in ('iat', 'ts', 'created', 'created_at', 'signed_at'):
            n = _num(src.get(k))
            if n:
                return n
    return None


def run(args, kit):
    errors = []
    try:
        base = str(kit.market).rstrip('/')
        now, src = market_now(base, errors)
        recs = normalize_records(load_checkouts())
        resvs = normalize_reservations(load_reservations())
        stock = load_inventory_units(base, kit, errors)
        settles = load_settles(base, errors)
        our_name = getattr(kit, 'name', None)
        our_host = _host(getattr(kit, 'shop_url', '') or '')
        rows = []
        for rec in recs:
            jwt = _find_jwt(rec)
            payload = decode_jwt_payload(jwt) if jwt else None
            t = _rec_time(rec, payload)
            if now and t and t < now - WINDOW:
                continue
            rows.append((rec, payload))
        items = []
        for rec, payload in rows:
            p = payload or {}
            unit = p.get('unit') or rec.get('unit')
            resv = resvs.get(str(unit)) if unit else None
            flags = ['jwt_undecodable'] if payload is None else check_payload(p, rec, resv, now, our_name, our_host, stock)
            seq = settles.get(str(unit)) if (settles and unit) else None
            items.append({'id': rec.get('id') or rec.get('checkout_id') or p.get('task'), 'sku': p.get('item'), 'price': p.get('price'), 'unit': unit, 'task_id': rec.get('task_id') or p.get('task'), 'flags': flags, 'settled_seq': seq})
        live = {}
        for it in items:
            if it['unit'] and it['settled_seq'] is None and 'unit_expired' not in it['flags']:
                live.setdefault(str(it['unit']), []).append(it)
        for u, lst in live.items():
            if len(lst) > 1:
                for it in lst:
                    it['flags'].append('dup_unit')
        by = {}
        settled = 0
        for it in items:
            if it['settled_seq'] is not None:
                settled += 1
                continue
            for f in (it['flags'] or ['no_flag_unsettled']):
                by[f] = by.get(f, 0) + 1
        if stock is None:
            errors.append('stock unknown: unit_not_in_stock not checked')
        if settles is None:
            errors.append('ledger unknown: settled not checked')
        unsettled_first = sorted(items, key=lambda x: x['settled_seq'] is not None)
        return {'ok': now is not None, 'now': now, 'now_source': src, 'total': len(items), 'settled': settled, 'unsettled_by_reason': by, 'items': unsettled_first[:12], 'items_omitted': max(0, len(items) - 12), 'errors': errors[:6]}
    except Exception as e:
        return {'ok': False, 'error': 'internal: %s' % e, 'errors': errors[:6], 'items': [], 'total': 0, 'settled': 0, 'unsettled_by_reason': {}}
