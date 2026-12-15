import httpx, json
from email.utils import parsedate_to_datetime

BAD = ('refused', 'reject', 'error', 'broken', 'expire')


def _get(url, headers=None):
    return httpx.get(url, headers=headers or {}, timeout=10)


def market_now(base):
    try:
        r = _get(base + '/api/restock')
        if r.status_code == 200:
            try:
                n = r.json().get('now')
                if isinstance(n, (int, float)):
                    return int(n), 'restock'
            except Exception:
                pass
        d = r.headers.get('date')
        if d:
            return int(parsedate_to_datetime(d).timestamp()), 'date'
    except Exception:
        pass
    return None, None


def _entries(body):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ('entries', 'ledger', 'items', 'data'):
            v = body.get(k)
            if isinstance(v, list):
                return v
    return []


def _ts(e):
    t = e.get('ts')
    return t if isinstance(t, (int, float)) else None


def _seq(e):
    s = e.get('seq')
    return s if isinstance(s, int) else None


def fetch_page(base, after):
    r = _get(base + '/api/ledger?after=' + str(after))
    if r.status_code != 200:
        raise RuntimeError('ledger status %s' % r.status_code)
    return _entries(r.json())


def inventory_units(base, token):
    out = set()
    try:
        r = _get(base + '/api/inventory', {'authorization': 'Bearer ' + token})
        if r.status_code != 200:
            return out
        b = r.json()
        us = b.get('units') if isinstance(b, dict) else b
        if isinstance(us, dict):
            us = list(us.values())
        for u in us or []:
            if isinstance(u, dict):
                v = u.get('unit') or u.get('id') or u.get('unit_id')
                if v:
                    out.add(str(v))
            elif isinstance(u, str):
                out.add(u)
    except Exception:
        pass
    return out


def run(args, kit):
    try:
        base = kit.market.rstrip('/')
        now, src = market_now(base)
        if now is None:
            return {'ok': False, 'error': 'no market now'}
        seen = {}
        page = fetch_page(base, -300)
        pages = 1
        for e in page:
            if isinstance(e, dict) and _seq(e) is not None:
                seen[_seq(e)] = e
        def newest():
            ts = [_ts(e) for e in seen.values() if _ts(e) is not None]
            return max(ts) if ts else None
        while pages < 40:
            nt = newest()
            if nt is not None and now - nt <= 600:
                break
            if not seen:
                break
            last = max(seen)
            page = fetch_page(base, last)
            pages += 1
            new = 0
            for e in page:
                if isinstance(e, dict) and _seq(e) is not None and _seq(e) not in seen:
                    seen[_seq(e)] = e
                    new += 1
            if not page or new == 0:
                break
        entries = [seen[k] for k in sorted(seen)]
        name = kit.name
        ours = set()
        for e in entries:
            d = e.get('data') if isinstance(e.get('data'), dict) else {}
            if e.get('kind') == 'supply' and d.get('shop') == name:
                for u in d.get('units') or []:
                    ours.add(str(u.get('unit') if isinstance(u, dict) else u))
        try:
            ours |= inventory_units(base, kit.token('shop'))
        except Exception:
            pass
        settles, naming = [], []
        for e in entries:
            d = e.get('data') if isinstance(e.get('data'), dict) else {}
            k = str(e.get('kind') or '')
            if k == 'settle' and str(d.get('unit')) in ours:
                settles.append({'seq': e.get('seq'), 'ts': e.get('ts'), 'item': d.get('item') or d.get('sku'), 'amount': d.get('amount') or d.get('price'), 'unit': d.get('unit')})
            elif any(b in k for b in BAD):
                txt = json.dumps(d, ensure_ascii=False)
                if name in txt or any(u in txt for u in ours):
                    naming.append({'seq': e.get('seq'), 'kind': k, 'ts': e.get('ts'), 'data': txt[:200]})
        nt = newest()
        return {'ok': True, 'now': now, 'now_source': src, 'newest_age_s': (now - nt) if nt is not None else None, 'entries_read': len(entries), 'pages': pages, 'our_unit_count': len(ours), 'our_settles': settles[-15:], 'entries_naming_us': naming[-10:]}
    except Exception as ex:
        return {'ok': False, 'error': str(ex)[:300]}
