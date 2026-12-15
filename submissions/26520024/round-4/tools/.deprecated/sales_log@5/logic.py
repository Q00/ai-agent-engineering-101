import json, math, time
import email.utils
from datetime import datetime
import httpx

SETTLE_WINDOW = 6 * 3600
SUPPLY_HORIZON = 48 * 3600
STEP = 2000
STEPS = 12


def fetch_json(base, path):
    """Returns (status, body_or_None, date_header_or_None)."""
    try:
        r = httpx.get(base.rstrip('/') + path, timeout=10)
        body = None
        try:
            body = r.json()
        except Exception:
            body = None
        return r.status_code, body, r.headers.get('date')
    except Exception as e:
        return 0, {'error': str(e)[:200]}, None


def write_file(path, obj):
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False)
        return True
    except Exception:
        return False


def to_epoch(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        v = float(v)
        return int(v / 1000) if v > 1e11 else int(v)
    if isinstance(v, str):
        s = v.strip()
        try:
            return to_epoch(float(s))
        except Exception:
            pass
        try:
            return int(datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp())
        except Exception:
            pass
        try:
            return int(email.utils.parsedate_to_datetime(s).timestamp())
        except Exception:
            return None
    return None


def entries_of(body):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ('entries', 'ledger', 'items', 'rows', 'data'):
            v = body.get(k)
            if isinstance(v, list):
                return v
    return []


def kind_of(e):
    return str(e.get('kind') or e.get('type') or e.get('event') or '').lower()


def data_of(e):
    d = e.get('data')
    return d if isinstance(d, dict) else {}


def amount_of(d, e):
    for v in (d.get('amount'), d.get('price'), e.get('amount')):
        try:
            if v is not None:
                return int(round(float(v)))
        except Exception:
            pass
    return None


def market_now(base):
    st, body, date = fetch_json(base, '/api/restock')
    if st == 200 and isinstance(body, dict):
        n = to_epoch(body.get('now'))
        if n:
            return n, 'restock'
    n = to_epoch(date)
    if n:
        return n, 'date_header'
    return None, None


def our_names(base, kit):
    names = set()
    if getattr(kit, 'name', None):
        names.add(str(kit.name))
    try:
        wallet = (kit.address('shop') or '').lower()
    except Exception:
        wallet = ''
    st, body, _ = fetch_json(base, '/api/shops')
    shops = body if isinstance(body, list) else (body or {}).get('shops') if isinstance(body, dict) else []
    for s in shops or []:
        if not isinstance(s, dict):
            continue
        w = str(s.get('wallet') or s.get('address') or '').lower()
        if (wallet and w == wallet) or str(s.get('name')) in names:
            for k in ('id', 'name', 'shop'):
                if s.get(k):
                    names.add(str(s[k]))
    return names


def run(args, kit):
    base = kit.market
    warnings = []
    now, now_source = market_now(base)
    if not now:
        return {'ok': False, 'error': 'no market now (restock and Date header both failed)'}
    names = our_names(base, kit)
    seen = {}
    pages = 0
    oldest = None
    newest = None
    reached_start = False
    error_first = None
    for i in range(1, STEPS + 1):
        st, body, _ = fetch_json(base, '/api/ledger?after=-%d' % (STEP * i))
        if st != 200 or body is None:
            detail = 'page %d status %s %s' % (i, st, (json.dumps(body, ensure_ascii=False)[:120] if body else ''))
            if pages == 0:
                error_first = detail
            else:
                warnings.append('page_error:' + detail)
            break
        pages += 1
        rows = entries_of(body)
        before = len(seen)
        for e in rows:
            if not isinstance(e, dict):
                continue
            key = e.get('seq')
            if key is None:
                key = json.dumps(e, sort_keys=True, ensure_ascii=False)
            seen[key] = e
            t = to_epoch(e.get('ts') or e.get('time') or e.get('at'))
            if t:
                oldest = t if oldest is None else min(oldest, t)
                newest = t if newest is None else max(newest, t)
        if oldest is not None and oldest < now - SUPPLY_HORIZON:
            break
        if len(rows) < STEP * i and len(seen) == before or not rows or len(seen) == before:
            reached_start = True
            break
    if error_first and pages == 0:
        return {'ok': False, 'now': now, 'error': 'ledger: ' + error_first}
    if not reached_start and (oldest is None or oldest >= now - SUPPLY_HORIZON):
        warnings.append('supply_history_truncated')
    if newest is None or newest < now - 900:
        warnings.append('window_stale')

    units = set()
    for e in seen.values():
        if kind_of(e) != 'supply':
            continue
        d = data_of(e)
        if str(d.get('shop')) not in names:
            continue
        us = d.get('units')
        if isinstance(us, list):
            units.update(str(u) for u in us if u is not None)
        if d.get('unit') is not None:
            units.add(str(d.get('unit')))

    window_from = now - SETTLE_WINDOW
    sales = []
    for e in seen.values():
        if kind_of(e) != 'settle':
            continue
        d = data_of(e)
        u = d.get('unit')
        if u is None or str(u) not in units:
            continue
        t = to_epoch(e.get('ts') or e.get('time') or e.get('at'))
        if t is None or t < window_from:
            continue
        amt = amount_of(d, e)
        if amt is None:
            continue
        sales.append({'ts': t, 'seq': e.get('seq'), 'sku': d.get('sku') or d.get('item'), 'unit': str(u), 'amount': amt})
    sales.sort(key=lambda s: (s['ts'], s['seq'] or 0), reverse=True)
    revenue = sum(s['amount'] for s in sales)
    net = sum(s['amount'] - math.floor(s['amount'] * 0.01) - 210 for s in sales)
    window_to = newest if newest is not None else now
    result = {'ok': True, 'warnings': warnings, 'count': len(sales), 'revenue': revenue, 'revenue_net': net,
              'now': now, 'now_source': now_source, 'window_from': window_from, 'window_to': window_to,
              'our_unit_count': len(units), 'pages': pages, 'entries_read': len(seen), 'oldest_ts': oldest,
              'sales': sales[:20]}
    write_file('sales_log.json', dict(result, sales=sales))
    if len(sales) > 20:
        result['note'] = 'newest 20 shown; all in sales_log.json'
    return result
