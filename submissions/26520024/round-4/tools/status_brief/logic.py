import json, time, calendar
from email.utils import parsedate_to_datetime
import httpx


def _parse_ts(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) / 1000.0 if v > 1e12 else float(v)
    if isinstance(v, str):
        s = v.strip()
        try:
            return float(s)
        except Exception:
            pass
        try:
            from datetime import datetime
            return datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
        except Exception:
            return None
    return None


def load_restock(kit):
    r = httpx.get(kit.market + '/api/restock', timeout=8)
    date = r.headers.get('date')
    body = r.json() if r.status_code == 200 else {}
    return body if isinstance(body, dict) else {}, date


def load_inventory(kit):
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=10)
    if r.status_code != 200:
        return {'_error': 'inventory status %s' % r.status_code, '_status': r.status_code}
    b = r.json()
    return b if isinstance(b, dict) else {'units': b if isinstance(b, list) else []}


def write_detail(rows):
    with open('status_brief.json', 'w', encoding='utf-8') as f:
        json.dump(rows, f, ensure_ascii=False)


def _units(inv):
    for k in ('units', 'inventory', 'items', 'stock'):
        v = inv.get(k)
        if isinstance(v, list):
            return v
    return []


def run(args, kit):
    try:
        try:
            rs, date = load_restock(kit)
        except Exception as e:
            rs, date = {}, None
        inv = load_inventory(kit)
        if inv.get('_error'):
            return {'ok': False, 'error': inv['_error'], 'status': inv.get('_status')}
        now, src = _parse_ts(rs.get('now')), 'restock'
        if now is None:
            now, src = _parse_ts(inv.get('now')), 'inventory'
        if now is None and date:
            try:
                now, src = parsedate_to_datetime(date).timestamp(), 'http_date'
            except Exception:
                now = None
        if now is None:
            return {'ok': False, 'error': 'no market now'}
        rows, expiring, expired, noexp, by = [], [], 0, 0, {}
        for u in _units(inv):
            if not isinstance(u, dict):
                continue
            sku = u.get('sku') or u.get('item') or '?'
            exp = _parse_ts(u.get('expires_at', u.get('expires')))
            hl = None if exp is None else round((exp - now) / 3600.0, 1)
            row = {'sku': sku, 'name': str(u.get('name') or '')[:20], 'unit': u.get('unit') or u.get('id'),
                   'grade': u.get('grade'), 'hours_left': hl}
            rows.append(row)
            if hl is None:
                noexp += 1
            elif hl <= 0:
                expired += 1
                continue
            elif hl < 6:
                expiring.append(row)
            by[sku] = by.get(sku, 0) + 1
        expiring.sort(key=lambda r: r['hours_left'])
        detail = 'status_brief.json'
        try:
            write_detail({'now': now, 'units': rows})
        except Exception as e:
            detail = 'not written: %s' % e
        top = sorted(by.items(), key=lambda kv: -kv[1])[:10]
        return {'ok': True, 'now': now, 'now_source': src,
                'restock': {'open': rs.get('open'), 'opens_at': rs.get('opens_at', rs.get('next_open')), 'closes_at': rs.get('closes_at')},
                'balance': inv.get('balance'), 'unit_count': len(rows),
                'expiring_6h': expiring[:10], 'expired_count': expired, 'no_expiry_count': noexp,
                'by_sku_top': [{'sku': k, 'n': n} for k, n in top], 'detail_file': detail}
    except Exception as e:
        return {'ok': False, 'error': '%s: %s' % (type(e).__name__, e)}
