import json
import math
import time
from pathlib import Path

import httpx

URL = 'https://market.ourolabs.ai/api/inventory'
LOCKS = Path('data/checkout_locks.json')


def snapshot_locks():
    try:
        obj = json.loads(LOCKS.read_text(encoding='utf-8'))
        if not isinstance(obj, dict):
            return None
        for x in obj.values():
            expiry = x.get('expires_at') if isinstance(x, dict) else None
            if type(expiry) not in (float, int) or not math.isfinite(expiry) or expiry < 0:
                return None
        return obj
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, OverflowError, RecursionError):
        return None


def stock_view(args, doc, now, locks):
    q = args.get('q', '').strip().casefold()
    offset, limit = args.get('offset', 0), args.get('limit', 8)
    if not isinstance(doc, dict) or type(doc.get('balance')) is not int or not isinstance(doc.get('units'), list):
        return {'ok': False, 'error': 'invalid_inventory'}
    rows, total, seen = [], 0, set()
    for u in doc['units']:
        if not isinstance(u, dict) or any(not isinstance(u.get(k), str) or not u[k] for k in ('unit', 'sku', 'name', 'grade')) or type(u.get('cost')) is not int or u['cost'] < 0 or u['unit'] in seen:
            return {'ok': False, 'error': 'invalid_unit'}
        seen.add(u['unit'])
        total += u['cost']
        if q and q not in u['name'].casefold() and q != u['sku'].casefold():
            continue
        row = {k: u.get(k) for k in ('unit', 'sku', 'name', 'kind', 'cost', 'grade', 'expires_at')}
        bought = u.get('bought_at', u.get('acquired_at'))
        if type(bought) not in (int, float) or not 0 < bought <= now:
            bought = None
        lock = locks.get(u['unit'], {}).get('expires_at') if locks is not None else None
        row.update({'stocked_at': bought, 'age_hours': round((now - bought) / 3600, 2) if bought else None, 'lock': 'unknown' if locks is None else 'held' if lock and lock > now else 'free', 'locked_until': lock if lock and lock > now else None})
        rows.append(row)
    end = offset + limit
    return {'ok': True, 'balance': doc['balance'], 'start': doc.get('start'), 'stock_count': len(seen), 'stock_cost': total, 'restock': doc.get('restock'), 'matched': len(rows), 'units': rows[offset:end], 'next_offset': end if end < len(rows) else None}


def query(args, kit, client):
    q, offset, limit = args.get('q', ''), args.get('offset', 0), args.get('limit', 8)
    if not isinstance(q, str) or len(q) > 100 or type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 12:
        return {'ok': False, 'error': 'invalid_arguments'}
    try:
        r = client.get(URL, headers={'Authorization': 'Bearer ' + kit.token('shop'), 'Accept': 'application/json'})
        if r.status_code != 200:
            return {'ok': False, 'error': 'http_error', 'status': r.status_code}
        return stock_view(args, r.json(), time.time(), snapshot_locks())
    except httpx.RequestError:
        return {'ok': False, 'error': 'inventory_unreachable'}
    except (ValueError, TypeError, RecursionError):
        return {'ok': False, 'error': 'invalid_inventory'}


def run(args, kit):
    with httpx.Client(timeout=8, trust_env=False, follow_redirects=False) as client:
        return query(args, kit, client)
