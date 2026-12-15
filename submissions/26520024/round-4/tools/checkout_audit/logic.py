import json, re, base64, os
import httpx
from email.utils import parsedate_to_datetime

SKU_RE = re.compile(r'^G[0-9a-f]{8}$')
SHOP_URL_NOTE = 'shop_url is compared with the current card URL only; checkouts signed before a tunnel restart may fail shop_url falsely.'


def load_offers():
    try:
        with open('offers_log.json', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def http_get(url, headers=None):
    r = httpx.get(url, headers=headers or {}, timeout=10)
    return r.status_code, r.headers.get('date'), (r.json() if r.status_code == 200 else r.text[:200])


def find_jwts(obj, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == 'checkout_jwt' and isinstance(v, str):
                out.append(v)
            else:
                find_jwts(v, out)
    elif isinstance(obj, list):
        for v in obj:
            find_jwts(v, out)


def decode_payload(jwt):
    part = jwt.split('.')[1]
    part += '=' * (-len(part) % 4)
    return json.loads(base64.urlsafe_b64decode(part).decode('utf-8'))


def entry_time(e):
    if isinstance(e, dict):
        for k in ('ts', 'logged_at', 'time', 'at', 'now'):
            v = e.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return float(v)
    return None


def as_list(body, *keys):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in keys:
            if isinstance(body.get(k), list):
                return body[k]
    return []


def market_now(m):
    st, date, body = http_get(m + '/api/restock')
    if st == 200 and isinstance(body, dict) and isinstance(body.get('now'), (int, float)):
        return float(body['now']), 'restock'
    if date:
        return parsedate_to_datetime(date).timestamp(), 'date_header'
    return None, None


def run(args, kit):
    try:
        return _run(kit)
    except Exception as e:
        return {'ok': False, 'error': type(e).__name__ + ': ' + str(e)[:300], 'note': ''}


def _run(kit):
    log = load_offers()
    entries = as_list(log, 'offers', 'entries', 'log') if log else []
    found = []
    for e in entries:
        js = []
        find_jwts(e, js)
        for j in js:
            found.append((j, entry_time(e)))
    if not found:
        return {'ok': True, 'checked': 0, 'reports': [], 'unsettled_over_10min': [], 'note': 'offers_log.json is missing or holds no checkout_jwt'}
    found = found[-5:]
    m = kit.market.rstrip('/')
    now, now_src = market_now(m)
    if now is None:
        return {'ok': False, 'error': 'no market time (restock and Date header both failed)', 'note': ''}
    st, _, inv = http_get(m + '/api/inventory', {'authorization': 'Bearer ' + kit.token('shop')})
    if st != 200:
        return {'ok': False, 'error': 'inventory HTTP %s' % st, 'note': ''}
    units = {}
    for u in as_list(inv, 'units', 'items', 'inventory'):
        if isinstance(u, dict) and u.get('unit'):
            units[u['unit']] = u
    st, _, shops = http_get(m + '/api/shops')
    if st != 200:
        return {'ok': False, 'error': 'shops HTTP %s' % st, 'note': ''}
    shop_names = set()
    for s in as_list(shops, 'shops', 'items'):
        if isinstance(s, dict):
            shop_names.add(s.get('name') or s.get('shop'))
        elif isinstance(s, str):
            shop_names.add(s)
    st, _, led = http_get(m + '/api/ledger?after=-800')
    if st != 200:
        return {'ok': False, 'error': 'ledger HTTP %s' % st, 'note': ''}
    settled_units = set()
    for x in as_list(led, 'entries', 'ledger', 'items'):
        if isinstance(x, dict) and (x.get('kind') or x.get('type') or x.get('op')) == 'settle':
            d = x.get('data') if isinstance(x.get('data'), dict) else x
            if d.get('unit'):
                settled_units.add(d['unit'])
    reports, payloads = [], []
    for jwt, logged in found:
        try:
            payloads.append((decode_payload(jwt), logged))
        except Exception as e:
            payloads.append((None, str(e)[:80]))
    ids = [p.get('id') for p, _ in payloads if isinstance(p, dict)]
    tasks = [p.get('task') for p, _ in payloads if isinstance(p, dict)]
    for p, logged in payloads:
        if not isinstance(p, dict):
            reports.append({'id': None, 'unit': None, 'failing_fields': ['jwt_decode'], 'settled': False, 'age_s': None, 'skew_s': None})
            continue
        f = []
        unit = p.get('unit')
        inv_u = units.get(unit) if isinstance(unit, str) else None
        item = p.get('item')
        if not (isinstance(item, str) and SKU_RE.match(item)) or (inv_u and inv_u.get('sku') != item):
            f.append('item')
        if type(p.get('price')) is not int:
            f.append('price')
        for k, lst in (('id', ids), ('task', tasks)):
            v = p.get(k)
            if not (isinstance(v, str) and v) or lst.count(v) > 1:
                f.append(k)
        if p.get('shop') != kit.name or kit.name not in shop_names:
            f.append('shop')
        if not (isinstance(p.get('shop_url'), str) and p['shop_url'].startswith(kit.shop_url.rstrip('/'))):
            f.append('shop_url')
        if p.get('currency') != 'credits':
            f.append('currency')
        iat = p.get('iat')
        skew = None
        if not isinstance(iat, (int, float)) or isinstance(iat, bool):
            f.append('iat')
        else:
            if isinstance(logged, float):
                skew = round(iat - logged, 1)
                if abs(skew) > 60:
                    f.append('iat')
            elif iat > now + 60:
                f.append('iat')
        settled = isinstance(unit, str) and unit in settled_units
        if inv_u is None:
            if not settled:
                f.append('unit')
        else:
            exp = inv_u.get('expires_at')
            if isinstance(exp, (int, float)) and exp <= now:
                f.append('unit_expired')
            if p.get('claim') != inv_u.get('grade'):
                f.append('claim')
        w = p.get('warranty_hours')
        if type(w) is not int or not 0 <= w <= 72:
            f.append('warranty_hours')
        age = round(now - iat, 1) if isinstance(iat, (int, float)) and not isinstance(iat, bool) else None
        reports.append({'id': p.get('id'), 'unit': unit, 'failing_fields': f, 'settled': settled, 'age_s': age, 'skew_s': skew})
    unsettled = [r['unit'] for r in reports if r['unit'] and not r['settled']]
    for r in reports:
        if r['unit'] and not r['settled'] and unsettled.count(r['unit']) > 1:
            r['failing_fields'].append('unit_duplicate')
    over = [r['id'] for r in reports if not r['settled'] and r['age_s'] is not None and r['age_s'] > 600]
    return {'ok': True, 'checked': len(reports), 'now': now, 'now_source': now_src, 'note': SHOP_URL_NOTE, 'reports': reports, 'unsettled_over_10min': over}
