import httpx
from email.utils import parsedate_to_datetime


def _get(url, params=None):
    return httpx.get(url, params=params, timeout=15)


def _entries(body):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ('entries', 'items', 'ledger', 'rows', 'data'):
            v = body.get(k)
            if isinstance(v, list):
                return v
    return []


def _num(v):
    try:
        if v is None or isinstance(v, bool):
            return None
        return int(round(float(v)))
    except Exception:
        return None


def _ts(v):
    if v is None:
        return None
    n = _num(v)
    if n is not None:
        return n // 1000 if n > 10**11 else n
    try:
        from datetime import datetime
        return int(datetime.fromisoformat(str(v).replace('Z', '+00:00')).timestamp())
    except Exception:
        return None


def _kind(e):
    return str(e.get('kind') or e.get('type') or e.get('event') or '').lower()


def _data(e):
    d = e.get('data')
    return d if isinstance(d, dict) else e


def _our_ids(kit):
    ids = set()
    if kit.name:
        ids.add(str(kit.name))
    try:
        addr = (kit.address('shop') or '').lower()
    except Exception:
        addr = ''
    try:
        r = _get(kit.market + '/api/shops')
        if r.status_code == 200:
            b = r.json()
            shops = b if isinstance(b, list) else (b.get('shops') or b.get('items') or [])
            for s in shops:
                if not isinstance(s, dict):
                    continue
                w = str(s.get('wallet') or s.get('address') or '').lower()
                if (addr and w == addr) or s.get('name') == kit.name:
                    for k in ('id', 'name', 'shop', 'slug'):
                        if s.get(k):
                            ids.add(str(s[k]))
    except Exception:
        pass
    return ids


def load_ledger(kit):
    seen, now, now_src, latest, status = {}, None, None, None, None
    after, pages = -2000, 0
    while pages < 10:
        try:
            r = _get(kit.market + '/api/ledger', {'after': after})
        except Exception as ex:
            return {'ok': False, 'status': None, 'error': 'ledger: %s' % ex}
        pages += 1
        status = r.status_code
        if r.status_code != 200:
            if pages == 1:
                return {'ok': False, 'status': r.status_code, 'error': (r.text or '')[:200]}
            break
        try:
            body = r.json()
        except Exception:
            return {'ok': False, 'status': r.status_code, 'error': 'ledger not JSON'}
        if isinstance(body, dict):
            if now is None and _ts(body.get('now')) is not None:
                now, now_src = _ts(body.get('now')), 'ledger'
            for k in ('latest', 'latest_seq', 'last_seq', 'head', 'seq'):
                if _num(body.get(k)) is not None:
                    latest = _num(body.get(k))
                    break
        if now is None:
            try:
                now, now_src = int(parsedate_to_datetime(r.headers.get('date')).timestamp()), 'date_header'
            except Exception:
                pass
        new = 0
        for e in _entries(body):
            if isinstance(e, dict) and _num(e.get('seq')) is not None:
                s = _num(e['seq'])
                if s not in seen:
                    seen[s] = e
                    new += 1
        if not seen or new == 0:
            break
        top = max(seen)
        if latest is None or top >= latest:
            break
        after = top
    return {'ok': True, 'entries': [seen[k] for k in sorted(seen)], 'now': now,
            'now_source': now_src, 'latest': latest, 'pages': pages}


def run(args, kit):
    led = load_ledger(kit)
    if not led.get('ok'):
        return led
    ents, now = led['entries'], led['now']
    ours = _our_ids(kit)
    units = set()
    for e in ents:
        if _kind(e) != 'supply':
            continue
        d = _data(e)
        if str(d.get('shop') or e.get('shop') or '') not in ours:
            continue
        us = d.get('units')
        if isinstance(us, list):
            units.update(str(u) for u in us)
        elif d.get('unit'):
            units.add(str(d['unit']))
    sales, skipped, gross, net, by_sku = [], 0, 0, 0, {}
    for e in ents:
        if _kind(e) != 'settle':
            continue
        d = _data(e)
        u = d.get('unit')
        if u is None or str(u) not in units:
            continue
        p = _num(d.get('amount'))
        if p is None:
            p = _num(d.get('price'))
        if p is None:
            skipped += 1
            continue
        n = p - (p // 100) - 210
        sku = d.get('item') or d.get('sku')
        gross += p
        net += n
        b = by_sku.setdefault(str(sku), {'n': 0, 'net': 0})
        b['n'] += 1
        b['net'] += n
        sales.append({'seq': _num(e.get('seq')), 'ts': _ts(e.get('ts') or e.get('time')),
                      'sku': sku, 'unit': u, 'amount': p})
    first = _num(ents[0].get('seq')) if ents else None
    last = _num(ents[-1].get('seq')) if ents else None
    last_ts = _ts(ents[-1].get('ts') or ents[-1].get('time')) if ents else None
    warnings = []
    if not ents:
        warnings.append('ledger_empty')
    if now is not None and last_ts is not None and now - last_ts > 600:
        warnings.append('window_stale')
    if led.get('latest') is not None and last is not None and last < led['latest']:
        warnings.append('not_reached_latest')
    if not units:
        warnings.append('no_own_units_in_window')
    return {'ok': True, 'now': now, 'now_source': led['now_source'], 'first_seq': first,
            'last_seq': last, 'last_ts': last_ts, 'pages': led['pages'],
            'our_units_count': len(units), 'sales_count': len(sales),
            'skipped_no_price': skipped, 'revenue_gross': gross, 'revenue_net': net,
            'by_sku': by_sku, 'last': sales[-10:][::-1], 'warnings': warnings}
