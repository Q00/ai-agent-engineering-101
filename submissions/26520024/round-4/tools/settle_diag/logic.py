import httpx, email.utils, datetime

def http_get(url, params=None):
    try:
        r = httpx.get(url, params=params, timeout=10)
        try:
            body = r.json()
        except Exception:
            body = None
        return r.status_code, body, r.headers.get('date')
    except Exception as e:
        return 0, {'error': str(e)[:200]}, None

def to_epoch(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        v = float(v)
        return v / 1000.0 if v > 1e12 else v
    if isinstance(v, str):
        s = v.strip()
        try:
            return to_epoch(float(s))
        except Exception:
            pass
        try:
            d = datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))
            if d.tzinfo is None:
                d = d.replace(tzinfo=datetime.timezone.utc)
            return d.timestamp()
        except Exception:
            pass
        try:
            return email.utils.parsedate_to_datetime(s).timestamp()
        except Exception:
            return None
    return None

def entries_of(body):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ('entries', 'ledger', 'items', 'rows', 'data'):
            if isinstance(body.get(k), list):
                return body[k]
    return []

def fld(e, *names):
    d = e.get('data') if isinstance(e.get('data'), dict) else {}
    for n in names:
        if e.get(n) is not None:
            return e.get(n)
        if d.get(n) is not None:
            return d.get(n)
    return None

def seq_of(e):
    try:
        return int(e.get('seq'))
    except Exception:
        return None

def run(args, kit):
    try:
        base = str(kit.market).rstrip('/')
        now, src = None, None
        st, body, date_h = http_get(base + '/api/restock')
        if st == 200 and isinstance(body, dict):
            now = to_epoch(body.get('now'))
            if now is not None:
                src = 'restock'
        if now is None and date_h:
            now = to_epoch(date_h); src = 'restock_date' if now else None
        merged, errors = {}, []
        for n in (-300, -3000):
            st2, b2, dh2 = http_get(base + '/api/ledger', {'after': n})
            if st2 != 200:
                errors.append('ledger after=%d status %s' % (n, st2))
                continue
            if now is None and dh2:
                now = to_epoch(dh2); src = 'ledger_date' if now else None
            for e in entries_of(b2):
                if isinstance(e, dict) and seq_of(e) is not None:
                    merged[seq_of(e)] = e
        if now is None:
            return {'ok': False, 'error': 'no market now', 'errors': errors}
        if not merged:
            return {'ok': False, 'error': 'empty ledger', 'errors': errors, 'now': now}
        ents = [merged[s] for s in sorted(merged)]
        newest = ents[-1]
        nts = to_epoch(fld(newest, 'ts', 'time', 'at'))
        me = str(getattr(kit, 'name', '') or '')
        ours = set()
        for e in ents:
            if str(e.get('kind', '')).lower() == 'supply' and str(fld(e, 'shop') or '') == me:
                us = fld(e, 'units')
                if isinstance(us, list):
                    for u in us:
                        if isinstance(u, dict):
                            u = u.get('unit') or u.get('id')
                        if u:
                            ours.add(str(u))
        kinds = {'settle': 0, 'supply': 0, 'expire': 0, 'broken': 0, 'other': 0}
        last_settle, our_settles = None, []
        for e in ents:
            k = str(e.get('kind', '')).lower()
            ts = to_epoch(fld(e, 'ts', 'time', 'at'))
            if k == 'settle':
                if ts is not None and (last_settle is None or ts > last_settle):
                    last_settle = ts
                u = fld(e, 'unit')
                if u is not None and str(u) in ours:
                    our_settles.append({'seq': seq_of(e), 'sku': fld(e, 'sku', 'item'), 'amount': fld(e, 'amount', 'price'), 'unit': str(u)})
            if ts is not None and ts >= now - 7200:
                kinds[k if k in kinds else 'other'] += 1
        return {'ok': True, 'now': now, 'now_source': src, 'newest_seq': seq_of(newest),
                'newest_age_s': (round(now - nts, 1) if nts is not None else None),
                'entries_read': len(ents), 'kinds': kinds, 'market_settles_2h': kinds['settle'],
                'last_settle_age_s': (round(now - last_settle, 1) if last_settle is not None else None),
                'our_unit_count': len(ours), 'our_settles_total': len(our_settles),
                'our_settles': our_settles[-20:][::-1], 'errors': errors}
    except Exception as e:
        return {'ok': False, 'error': 'exception: %s' % str(e)[:300]}
