import json, base64, os
import httpx
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

def load_json(name):
    try:
        with open(name, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None

def _host(u):
    try:
        return (urlparse(u).hostname or '').lower() if isinstance(u, str) and u else ''
    except Exception:
        return ''

def _get(c, url):
    try:
        r = c.get(url)
        try:
            body = r.json()
        except Exception:
            body = None
        return r.status_code, body, (r.headers.get('date') if r.headers else None)
    except Exception as e:
        return None, None, str(e)[:120]

def _list(body, keys):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in keys:
            if isinstance(body.get(k), list):
                return body[k]
    return []

def _num(x):
    try:
        return float(x)
    except Exception:
        return None

def _jwts(obj, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ('checkout_jwt', 'jwt') and isinstance(v, str) and v.count('.') == 2:
                out.append(v)
            else:
                _jwts(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _jwts(v, out)

def _decode(j):
    try:
        p = j.split('.')[1]
        p += '=' * (-len(p) % 4)
        return json.loads(base64.urlsafe_b64decode(p).decode('utf-8'))
    except Exception:
        return None

def run(args, kit):
    try:
        return _run(kit)
    except Exception as e:
        return {'ok': False, 'error': 'unexpected: ' + str(e)[:200]}

def _run(kit):
    m = str(kit.market).rstrip('/')
    name = getattr(kit, 'name', '') or ''
    try:
        wallet = (kit.address('shop') or '').lower()
    except Exception:
        wallet = ''
    kit_host = _host(getattr(kit, 'shop_url', '') or '')
    warnings = []
    with httpx.Client(timeout=8.0) as c:
        st, body, date = _get(c, m + '/api/restock')
        now, src = None, None
        if st == 200 and isinstance(body, dict) and _num(body.get('now')) is not None:
            now, src = _num(body.get('now')), 'restock'
        elif date and st is not None:
            try:
                now, src = parsedate_to_datetime(date).timestamp(), 'date_header'
            except Exception:
                pass
        lst, lbody, ldate = _get(c, m + '/api/ledger?after=-300')
        sst, sbody, _ = _get(c, m + '/api/shops')
    if now is None and ldate and lst is not None:
        try:
            now, src = parsedate_to_datetime(ldate).timestamp(), 'date_header'
        except Exception:
            pass
    if lst != 200:
        return {'ok': False, 'error': 'ledger status %s' % lst}
    entries = [e for e in _list(lbody, ['entries', 'ledger', 'items', 'rows']) if isinstance(e, dict)]
    def d(e):
        x = e.get('data')
        return x if isinstance(x, dict) else e
    def ts(e):
        return _num(e.get('ts', d(e).get('ts')))
    tss = [t for t in (ts(e) for e in entries) if t is not None]
    age = int(now - max(tss)) if (tss and now is not None) else None
    if age is None:
        warnings.append('ledger age unknown')
    elif age > 1800:
        warnings.append('ledger newest entry %d s old' % age)
    ours = set()
    for e in entries:
        if e.get('kind') == 'supply' and d(e).get('shop') == name:
            for u in d(e).get('units') or []:
                ours.add(u if isinstance(u, str) else (u.get('unit') or u.get('id')) if isinstance(u, dict) else str(u))
    rel = []
    for e in entries:
        k = e.get('kind')
        if k == 'supply':
            continue
        x = d(e)
        if x.get('shop') == name or x.get('unit') in ours:
            rel.append({'seq': e.get('seq'), 'kind': k, 'ts': ts(e), 'sku': x.get('sku'), 'unit': x.get('unit'), 'amount': x.get('amount'), 'reason': x.get('reason') or x.get('error')})
    rel.reverse()
    settles = [r for r in rel if r['kind'] == 'settle']
    shop = None
    for s in _list(sbody, ['shops', 'items']):
        if isinstance(s, dict) and s.get('name') == name:
            shop = s; break
    if shop is None and wallet:
        for s in _list(sbody, ['shops', 'items']):
            if isinstance(s, dict) and str(s.get('wallet') or '').lower() == wallet:
                shop = s; break
    lurl = (shop or {}).get('shop_url') or (shop or {}).get('url') or ''
    lhost = _host(lurl)
    listing = {'status': sst, 'listed': shop is not None, 'stock': (shop or {}).get('stock'), 'shop_url': lurl, 'listing_host': lhost, 'kit_host': kit_host}
    if shop is None:
        warnings.append('our shop not in /api/shops')
    elif lhost and kit_host and lhost != kit_host:
        warnings.append('listing host != kit.shop_url host')
    jw = []
    for f in ('offers_log.json', 'checkouts.json'):
        _jwts(load_json(f), jw)
    seen, uniq = set(), []
    for j in jw:
        if j not in seen:
            seen.add(j); uniq.append(j)
    cks = []
    for j in uniq[-5:][::-1]:
        p = _decode(j)
        if not isinstance(p, dict):
            cks.append({'flags': ['undecodable']}); continue
        cert = p.get('cert')
        ct = 'object' if isinstance(cert, dict) else 'string' if isinstance(cert, str) else 'missing' if cert is None else type(cert).__name__
        h = _host(p.get('shop_url'))
        flags = []
        if ct == 'string': flags.append('cert_string')
        if ct == 'missing': flags.append('cert_missing')
        if type(p.get('price')) is not int: flags.append('price_not_int')
        if not isinstance(p.get('task'), str): flags.append('task_missing')
        if lhost and h != lhost: flags.append('host_differs_listing')
        if kit_host and h != kit_host: flags.append('host_differs_kit')
        if p.get('unit') and ours and p.get('unit') not in ours: flags.append('unit_not_in_recent_supply')
        cks.append({'id': p.get('id'), 'item': p.get('item'), 'unit': p.get('unit'), 'price': p.get('price'), 'price_type': type(p.get('price')).__name__, 'task_present': isinstance(p.get('task'), str), 'cert_type': ct, 'host': h, 'host_eq_listing': bool(lhost) and h == lhost, 'host_eq_kit': bool(kit_host) and h == kit_host, 'flags': flags})
    if not cks:
        warnings.append('no checkout_jwt in offers_log.json/checkouts.json')
    return {'ok': True, 'warnings': warnings, 'now': now, 'now_source': src, 'newest_entry_age_s': age, 'ledger_count': len(entries), 'our_unit_ids': len(ours), 'settle_count': len(settles), 'ledger_ours': rel[:15], 'listing': listing, 'checkouts': cks}
