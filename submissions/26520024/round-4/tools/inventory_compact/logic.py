import httpx
from email.utils import parsedate_to_datetime

TIMEOUT = 10.0


def _num(x):
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, str):
        try:
            return float(x.strip())
        except Exception:
            pass
        try:
            from datetime import datetime
            s = x.strip().replace('Z', '+00:00')
            return datetime.fromisoformat(s).timestamp()
        except Exception:
            return None
    return None


def _date_header(resp):
    try:
        d = resp.headers.get('date')
        if d:
            return parsedate_to_datetime(d).timestamp()
    except Exception:
        pass
    return None


def load_inventory(kit):
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/inventory',
                      headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=TIMEOUT)
    except Exception as e:
        return {'ok': False, 'error': 'inventory network: %s' % e}
    if r.status_code != 200:
        return {'ok': False, 'error': 'inventory HTTP %s: %s' % (r.status_code, r.text[:200])}
    try:
        body = r.json()
    except Exception:
        return {'ok': False, 'error': 'inventory body is not JSON'}
    return {'ok': True, 'body': body, 'date': _date_header(r)}


def load_restock_now(kit):
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/restock', timeout=TIMEOUT)
        if r.status_code == 200:
            n = _num((r.json() or {}).get('now'))
            if n is not None:
                return n, 'restock'
        d = _date_header(r)
        if d is not None:
            return d, 'date_header'
    except Exception:
        pass
    return None, None


def _units(body):
    if isinstance(body, list):
        return body
    if not isinstance(body, dict):
        return []
    for k in ('units', 'inventory', 'items', 'stock'):
        v = body.get(k)
        if isinstance(v, list):
            return v
    return []


def run(args, kit):
    try:
        inv = load_inventory(kit)
        if not inv.get('ok'):
            return {'ok': False, 'error': inv.get('error', 'inventory failed')}
        body = inv.get('body')
        now, src = None, None
        if isinstance(body, dict):
            now = _num(body.get('now'))
            if now is not None:
                src = 'inventory'
        if now is None:
            now, src = load_restock_now(kit)
        if now is None and inv.get('date') is not None:
            now, src = inv['date'], 'date_header'
        if now is None:
            return {'ok': False, 'error': 'no market now'}
        rows, dropped = [], 0
        by_sku = {}
        for u in _units(body):
            if not isinstance(u, dict):
                continue
            sku = str(u.get('sku') or '?')
            uid = str(u.get('id') or u.get('unit') or '?')
            grade = str(u.get('grade') or '?')
            exp = _num(u.get('expires_at'))
            hl = None if exp is None else round((exp - now) / 3600.0, 1)
            if exp is not None and exp - now <= 0:
                dropped += 1
                continue
            cost = u.get('cost')
            cost = '' if cost is None else cost
            rows.append((sku, hl, uid, grade, cost))
            e = by_sku.setdefault(sku, {'n': 0, 'grades': {'A': 0, 'B': 0, 'C': 0}})
            e['n'] += 1
            e['grades'][grade] = e['grades'].get(grade, 0) + 1
        rows.sort(key=lambda r: (r[0], r[1] is None, r[1] if r[1] is not None else 0))
        units, used, truncated = [], 0, False
        for sku, hl, uid, grade, cost in rows:
            s = '%s|%s|%s|%s|%s' % (sku, uid, grade, 'null' if hl is None else hl, cost)
            if used + len(s) + 4 > 1100:
                truncated = True
                break
            units.append(s)
            used += len(s) + 4
        bal = body.get('balance') if isinstance(body, dict) else None
        return {'ok': True, 'balance': bal, 'now': now, 'now_source': src, 'count': len(rows),
                'dropped_expired': dropped, 'truncated': truncated, 'by_sku': by_sku, 'units': units}
    except Exception as e:
        return {'ok': False, 'error': 'unexpected: %s' % e}
