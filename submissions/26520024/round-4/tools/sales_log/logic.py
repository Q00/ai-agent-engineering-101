import json, time, email.utils
import httpx

PAGE = 3000
MAX_PAGES = 8
WINDOW = 6 * 3600
HORIZON = 48 * 3600
STALE = 900


def http_get(url):
    """Returns (status, body_or_None, date_header_epoch_or_None, error_or_None)."""
    try:
        r = httpx.get(url, timeout=10)
    except Exception as e:
        return 0, None, None, 'network: %s' % type(e).__name__
    d = None
    try:
        h = r.headers.get('date')
        if h:
            d = int(email.utils.parsedate_to_datetime(h).timestamp())
    except Exception:
        d = None
    body = None
    try:
        body = r.json()
    except Exception:
        body = None
    if r.status_code != 200:
        return r.status_code, body, d, 'http %s' % r.status_code
    return 200, body, d, None


def to_ts(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        v = float(v)
        if v > 1e12:
            v = v / 1000.0
        return int(v)
    if isinstance(v, str):
        s = v.strip()
        try:
            return to_ts(float(s))
        except Exception:
            pass
        try:
            from datetime import datetime
            return int(datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp())
        except Exception:
            return None
    return None


def to_amount(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v)
    if isinstance(v, str):
        try:
            return int(float(v.strip()))
        except Exception:
            return None
    return None


def entries_of(body):
    if isinstance(body, list):
        return body, None, None
    if isinstance(body, dict):
        for k in ('entries', 'ledger', 'items', 'data'):
            if isinstance(body.get(k), list):
                return body[k], body.get('now'), body.get('truncated')
        return [], body.get('now'), body.get('truncated')
    return None, None, None


def net_of(p):
    return p - p // 100 - 210


def run(args, kit):
    base = str(kit.market).rstrip('/')
    warnings = []
    now, src, date_any = None, None, None
    st, body, d, err = http_get(base + '/api/restock')
    date_any = d
    if isinstance(body, dict) and err is None:
        now = to_ts(body.get('now'))
        if now:
            src = 'restock'

    seen = {}
    pages = 0
    horizon_reached = False
    start_reached = False
    first_err = None
    truncated_left = False
    n = PAGE
    while pages < MAX_PAGES:
        st, body, d, err = http_get('%s/api/ledger?after=-%d' % (base, n))
        pages += 1
        date_any = date_any or d
        ents, lnow, trunc = entries_of(body) if err is None else (None, None, None)
        if ents is None:
            msg = err or 'bad ledger body'
            if pages == 1:
                first_err = msg
            else:
                warnings.append('page_error: page %d (after=-%d): %s' % (pages, n, msg))
                truncated_left = True
            break
        if now is None and to_ts(lnow):
            now, src = to_ts(lnow), 'ledger'
        before = len(seen)
        for e in ents:
            if not isinstance(e, dict):
                continue
            key = e.get('seq')
            if key is None:
                key = json.dumps(e, sort_keys=True, default=str)
            seen[key] = e
        if now is None and date_any:
            now, src = date_any, 'date_header'
        tss = [to_ts(e.get('ts')) for e in ents if isinstance(e, dict)]
        tss = [t for t in tss if t]
        if now is not None and tss and min(tss) < now - HORIZON:
            horizon_reached = True
            break
        if len(ents) < n or trunc is False or len(seen) == before:
            start_reached = True
            break
        n += PAGE
    else:
        truncated_left = True

    if now is None and date_any:
        now, src = date_any, 'date_header'
    if now is None:
        return {'ok': False, 'error': 'no market now', 'sales': [], 'count': 0,
                'warnings': warnings + ([first_err] if first_err else [])}
    if first_err:
        return {'ok': False, 'error': 'ledger: ' + first_err, 'now': now, 'sales': [],
                'count': 0, 'warnings': warnings}
    if horizon_reached or start_reached:
        truncated_left = False

    entries = list(seen.values())
    all_ts = [to_ts(e.get('ts')) for e in entries]
    all_ts = [t for t in all_ts if t]
    if not all_ts:
        warnings.append('ledger empty')
    elif max(all_ts) < now - STALE:
        warnings.append('window_stale: newest entry %d s old' % (now - max(all_ts)))

    me = kit.name
    units = set()
    supply_n = 0
    for e in entries:
        if e.get('kind') != 'supply':
            continue
        dt = e.get('data') if isinstance(e.get('data'), dict) else {}
        if dt.get('shop') != me:
            continue
        supply_n += 1
        us = dt.get('units')
        if isinstance(us, list):
            for u in us:
                if isinstance(u, str):
                    units.add(u)
                elif isinstance(u, dict) and u.get('unit') or isinstance(u, dict) and u.get('id'):
                    units.add(u.get('unit') or u.get('id'))
        if isinstance(dt.get('unit'), str):
            units.add(dt['unit'])

    sales, skipped = [], 0
    start = now - WINDOW
    for e in entries:
        if e.get('kind') != 'settle':
            continue
        dt = e.get('data') if isinstance(e.get('data'), dict) else {}
        unit = dt.get('unit') or e.get('unit')
        if unit not in units:
            continue
        ts = to_ts(e.get('ts'))
        if ts is None or ts < start:
            continue
        amt = to_amount(e.get('amount'))
        if amt is None:
            amt = to_amount(dt.get('amount'))
        if amt is None:
            amt = to_amount(dt.get('price'))
        if amt is None:
            skipped += 1
            continue
        sales.append({'seq': e.get('seq'), 'ts': ts, 'sku': dt.get('sku') or dt.get('item') or e.get('sku'),
                      'unit': unit, 'amount': amt, 'net': net_of(amt)})
    sales.sort(key=lambda s: s['ts'], reverse=True)
    if skipped:
        warnings.append('skipped %d settle(s) with no readable amount' % skipped)
    res = {'ok': True, 'now': now, 'now_source': src, 'scanned': len(entries), 'pages': pages,
           'supply_entries': supply_n, 'our_units': len(units), 'count': len(sales),
           'revenue': sum(s['amount'] for s in sales), 'revenue_net': sum(s['net'] for s in sales),
           'skipped_no_amount': skipped, 'truncated_left': truncated_left,
           'horizon_reached': horizon_reached, 'warnings': warnings, 'sales': sales[:30]}
    try:
        with open('sales_log.json', 'w', encoding='utf-8') as f:
            json.dump({'now': now, 'sales': sales}, f, ensure_ascii=False)
        res['details'] = 'sales_log.json'
    except Exception as e:
        res['warnings'].append('write failed: %s' % type(e).__name__)
    return res
