import httpx
from concurrent.futures import ThreadPoolExecutor

PATHS = {
    'restock': '/api/restock',
    'village': '/api/village',
    'ledger': '/api/ledger?after=-300',
    'supply': '/api/supply-prices',
    'shops': '/api/shops',
    'demand': '/api/demand',
}


def _get(base, path, headers=None):
    try:
        with httpx.Client(timeout=8.0) as c:
            r = c.get(base + path, headers=headers or {})
        if r.status_code != 200:
            return None, '%s: HTTP %s' % (path, r.status_code)
        try:
            return r.json(), None
        except Exception:
            return None, '%s: not JSON' % path
    except Exception as e:
        return None, '%s: %s' % (path, type(e).__name__)


def _first(d, *keys):
    if not isinstance(d, dict):
        return None
    for k in keys:
        if k in d and d[k] is not None:
            return d[k]
    return None


def _list(body, *keys):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in keys:
            v = body.get(k)
            if isinstance(v, list):
                return v
            if isinstance(v, dict):
                return [dict(x, sku=x.get('sku', s)) if isinstance(x, dict) else {'sku': s, 'value': x} for s, x in v.items()]
    return []


def _num(x):
    try:
        return float(x)
    except Exception:
        return None


def _sku(e):
    v = _first(e, 'sku', 'item', 'item_id', 'sku_id')
    if isinstance(v, dict):
        v = _first(v, 'sku', 'id')
    return v if isinstance(v, str) else (str(v) if v is not None else None)


def _shop(e):
    v = _first(e, 'shop', 'shop_id', 'seller', 'shop_name', 'to')
    if isinstance(v, dict):
        v = _first(v, 'name', 'id')
    return v


def _surge(body):
    out = []
    if isinstance(body, dict) and isinstance(body.get('surge'), list):
        for s in body['surge']:
            k = _sku(s) if isinstance(s, dict) else s
            if k and k not in out:
                out.append(str(k))
    for it in _list(body, 'items', 'prices', 'supply', 'skus', 'data'):
        if not isinstance(it, dict):
            continue
        st = str(it.get('status') or '').lower()
        flag = any(it.get(k) is True for k in ('surge', 'surging', 'is_surge')) or 'surg' in st
        k = _sku(it)
        if flag and k and k not in out:
            out.append(k)
    return out


def _names(supply):
    names = {}
    for it in _list(supply, 'items', 'prices', 'supply', 'skus', 'data'):
        if isinstance(it, dict):
            k = _sku(it)
            n = _first(it, 'name', 'title', 'label')
            if k and isinstance(n, str):
                names[k] = n
    return names


def run(args, kit):
    errors = []
    base = str(kit.market).rstrip('/')
    bodies = {}
    inv = None
    hdr = {}
    try:
        hdr = {'authorization': 'Bearer ' + kit.token('shop')}
    except Exception as e:
        errors.append('token: %s' % type(e).__name__)
    try:
        with ThreadPoolExecutor(max_workers=7) as ex:
            futs = {k: ex.submit(_get, base, p) for k, p in PATHS.items()}
            finv = ex.submit(_get, base, '/api/inventory', hdr) if hdr else None
            for k, f in futs.items():
                b, err = f.result()
                bodies[k] = b
                if err:
                    errors.append(err)
            if finv:
                inv, err = finv.result()
                if err:
                    errors.append(err)
    except Exception as e:
        errors.append('fetch: %s' % type(e).__name__)

    # our identity
    mine = set()
    try:
        for v in (getattr(kit, 'name', None),):
            if v:
                mine.add(str(v))
        if isinstance(inv, dict):
            for k in ('shop', 'shop_id', 'id', 'name', 'shop_name'):
                v = inv.get(k)
                if isinstance(v, dict):
                    for kk in ('id', 'name'):
                        if v.get(kk):
                            mine.add(str(v[kk]))
                elif isinstance(v, (str, int)) and v != '':
                    mine.add(str(v))
    except Exception:
        pass

    out = {'ok': True, 'errors': errors}

    r = bodies.get('restock') or {}
    out['restock'] = {'now': _first(r, 'now', 'server_now', 'time'),
                      'next_open': _first(r, 'next_open', 'opens_at', 'open_at'),
                      'closes_at': _first(r, 'closes_at', 'close_at'),
                      'open': _first(r, 'open', 'is_open')}
    v = bodies.get('village') or {}
    if isinstance(v, dict) and isinstance(v.get('village'), dict):
        v = v['village']
    out['village'] = {k: _first(v, k) for k in ('day', 'part', 'weather', 'market_day', 'payday', 'in_town')}

    names = _names(bodies.get('supply'))
    try:
        surge = _surge(bodies.get('supply'))
    except Exception as e:
        surge = []
        errors.append('surge: %s' % type(e).__name__)

    # ledger
    lb = bodies.get('ledger')
    out['raw_keys'] = {'ledger': list(lb.keys()) if isinstance(lb, dict) else type(lb).__name__,
                       'shops': None}
    entries = [e for e in _list(lb, 'entries', 'items', 'ledger') if isinstance(e, dict)]
    settles = [e for e in entries if str(e.get('kind', '')).lower() == 'settle']
    out['settle_count'] = len(settles)
    out['broken_count'] = sum(1 for e in entries if str(e.get('kind', '')).lower() == 'broken')

    def _order(e):
        n = _num(_first(e, 'seq', 'ts', 'at', 'time'))
        return n if n is not None else 0
    newest = sorted(settles, key=_order, reverse=True)
    out['settles_sample'] = [{'sku': _sku(e), 'amount': _first(e, 'amount', 'price', 'credits'), 'shop': _shop(e)} for e in newest[:8]]
    own = []
    agg = {}
    for e in settles:
        k = _sku(e)
        sh = _shop(e)
        amt = _num(_first(e, 'amount', 'price', 'credits'))
        if sh is not None and str(sh) in mine:
            own.append({'sku': k, 'amount': _first(e, 'amount', 'price', 'credits'), 'ts': _first(e, 'ts', 'at', 'time', 'seq')})
        if not k:
            continue
        a = agg.setdefault(k, {'sku': k, 'name': names.get(k), 'count': 0, 'total': 0.0, 'n': 0, 'shops': []})
        a['count'] += 1
        if amt is not None:
            a['total'] += amt
            a['n'] += 1
        if sh is not None and sh not in a['shops']:
            a['shops'].append(sh)
    out['own_settles'] = own
    top = sorted(agg.values(), key=lambda a: -a['count'])[:15]
    out['top_sold'] = [{'sku': a['sku'], 'name': a['name'], 'count': a['count'],
                        'avg_price': round(a['total'] / a['n']) if a['n'] else None, 'shops': a['shops']} for a in top]

    # shops / herd
    sb = bodies.get('shops')
    out['raw_keys']['shops'] = list(sb.keys()) if isinstance(sb, dict) else type(sb).__name__
    shops = [s for s in _list(sb, 'shops', 'items', 'data') if isinstance(s, dict)]
    out['shop_count'] = len(shops)
    held = {}
    ours = set()
    for s in shops:
        ident = {str(x) for x in (s.get('id'), s.get('name'), s.get('shop_id')) if x}
        is_me = bool(ident & mine)
        stock = _first(s, 'stock', 'inventory', 'items', 'skus') or []
        pairs = []
        if isinstance(stock, dict):
            for k, q in stock.items():
                qn = _num(_first(q, 'qty', 'stock', 'count', 'units') if isinstance(q, dict) else q)
                pairs.append((k, qn))
        elif isinstance(stock, list):
            for it in stock:
                if isinstance(it, dict):
                    qn = _num(_first(it, 'qty', 'stock', 'count', 'units'))
                    pairs.append((_sku(it), 1 if qn is None else qn))
                elif isinstance(it, str):
                    pairs.append((it, 1))
        seen = set()
        for k, q in pairs:
            if k and q and q > 0 and k not in seen:
                seen.add(k)
                held[k] = held.get(k, 0) + 1
                if is_me:
                    ours.add(k)
    if isinstance(inv, dict):
        for u in _list(inv, 'units', 'stock', 'inventory', 'items'):
            if isinstance(u, dict) and _sku(u):
                ours.add(_sku(u))
    herd = sorted([k for k, n in held.items() if n >= 3], key=lambda k: -held[k])
    out['herd'] = [{'sku': k, 'name': names.get(k), 'shops': held[k]} for k in herd]
    out['our_skus_in_herd'] = sorted(k for k in herd if k in ours)
    out['surge'] = surge
    out['our_skus_in_surge'] = sorted(k for k in surge if k in ours)

    d = bodies.get('demand')
    dl = _list(d, 'categories', 'demand', 'items', 'data')
    if not dl and isinstance(d, dict):
        dl = [{'category': k, 'value': x} for k, x in d.items()]
    out['demand'] = dl[:10]
    return out
