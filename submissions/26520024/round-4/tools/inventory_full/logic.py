import httpx
from email.utils import parsedate_to_datetime


def _num(x):
    try:
        if x is None:
            return None
        return float(x)
    except Exception:
        return None


def load_inventory(kit):
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + str(kit.token('shop'))}, timeout=10)
    except Exception as e:
        return None, None, {'ok': False, 'status': None, 'error': 'inventory: ' + str(e)[:200]}
    if r.status_code != 200:
        return None, None, {'ok': False, 'status': r.status_code, 'error': (r.text or '')[:300]}
    try:
        body = r.json()
    except Exception:
        return None, None, {'ok': False, 'status': r.status_code, 'error': 'inventory body is not JSON'}
    if not isinstance(body, dict):
        return None, None, {'ok': False, 'status': r.status_code, 'error': 'inventory body is not an object'}
    return body, r.headers.get('date'), None


def load_restock_now(kit):
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/restock', timeout=5)
        date_h = r.headers.get('date')
        if r.status_code == 200:
            b = r.json()
            if isinstance(b, dict):
                n = _num(b.get('now'))
                if n is not None:
                    return n, 'restock', date_h
        return None, None, date_h
    except Exception:
        return None, None, None


def _date_header(h):
    try:
        return float(parsedate_to_datetime(h).timestamp()) if h else None
    except Exception:
        return None


def run(args, kit):
    args = args or {}
    body, inv_date, err = load_inventory(kit)
    if err:
        return err
    now, src, rdate = load_restock_now(kit)
    if now is None:
        n = _num(body.get('now'))
        if n is not None:
            now, src = n, 'inventory'
    if now is None:
        d = _date_header(rdate) or _date_header(inv_date)
        if d is not None:
            now, src = d, 'date_header'
    skus = args.get('skus')
    keep = set(str(s) for s in skus) if isinstance(skus, list) and skus else None
    units = body.get('units')
    if not isinstance(units, list):
        units = []
    rows, dropped = [], 0
    for u in units:
        if not isinstance(u, dict):
            continue
        sku = u.get('sku')
        if keep is not None and sku not in keep:
            continue
        exp = _num(u.get('expires_at'))
        if exp is not None and now is not None and exp <= now:
            dropped += 1
            continue
        hl = round((exp - now) / 3600.0, 1) if (exp is not None and now is not None) else None
        rows.append({'sku': sku, 'name': str(u.get('name') or '')[:20], 'unit': u.get('unit'), 'grade': u.get('grade'), 'cost': u.get('cost'), 'list_price': u.get('list_price'), 'expires_at': u.get('expires_at'), 'hours_left': hl})
    rows.sort(key=lambda r: (r['hours_left'] is None, r['hours_left'] if r['hours_left'] is not None else 0))
    return {'ok': True, 'now': now, 'now_source': src, 'balance': body.get('balance'), 'count': len(rows), 'dropped_expired': dropped, 'units': rows}
