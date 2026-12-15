import json, time, urllib.request, urllib.error


def _req(url, token, body=None):
    h = {'accept': 'application/json'}
    if token:
        h['authorization'] = 'Bearer ' + token
    d = None
    if body is not None:
        d = json.dumps(body).encode()
        h['content-type'] = 'application/json'
    r = urllib.request.Request(url, data=d, headers=h, method='POST' if d else 'GET')
    try:
        with urllib.request.urlopen(r, timeout=30) as x:
            return x.status, json.loads(x.read().decode() or '{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or '{}')
        except Exception:
            return e.code, {}


def _acc(units, total, price, min_p, min_h, now):
    qty = 0
    bad = []
    for u in units:
        n = int(u.get('qty', 1))
        qty += n
        e = u.get('expires_at')
        if e is None:
            continue
        rem = float(e) - float(now)
        if rem < float(min_h) * 3600.0:
            bad.append([u.get('sku'), round(rem / 3600.0, 2)])
    net_u = int(price) - int(int(price) * 0.01) - 210
    profit = net_u * qty - int(total)
    need = int(min_p) * max(qty, 1)
    return {'qty': qty, 'net_per_unit': net_u, 'profit': profit, 'needed': need, 'short_shelf': bad, 'pass': bool(qty > 0 and net_u > 0 and not bad and profit >= need)}


def run(args, kit):
    sku = str(args.get('sku', ''))
    qty = max(1, min(20, int(args.get('qty', 1))))
    price = int(args.get('sale_price', 0))
    min_p = int(args.get('min_profit', 500))
    min_h = float(args.get('min_shelf_hours', 24))
    now = time.time()
    out = {'ok': False, 'sku': sku, 'qty': qty}
    snap = args.get('quote_snapshot')
    if snap is not None:
        units = snap.get('units') or [{'qty': qty, 'expires_at': snap.get('expires_at')}]
        a = _acc(units, int(snap.get('total', 0)), price, min_p, min_h, float(snap.get('now', now)))
        out.update({'mode': 'snapshot', 'accounting': a, 'ok': a['pass']})
        return out
    if getattr(kit, 'testing', False):
        out['error'] = 'network disabled in test'
        return out
    base = str(kit.market).rstrip('/')
    tok = kit.token('shop')
    st, rs = _req(base + '/api/restock', None)
    if not rs.get('open'):
        out.update({'error': 'supply_closed', 'restock': rs})
        return out
    st, q = _req(base + '/api/supply', tok, {'sku': sku, 'qty': qty})
    if st != 402 or not q.get('pay'):
        out.update({'error': 'no_quote', 'status': st, 'quote': q})
        return out
    units = q.get('units') or []
    a = _acc(units, int(q.get('total', 0)), price, min_p, min_h, now)
    out.update({'mode': 'quote', 'quote_total': q.get('total'), 'accounting': a, 'units': units, 'quote_id': q.get('quote')})
    if args.get('dry_run'):
        out['dry_run'] = True
        return out
    if not a['pass']:
        out['error'] = 'rejected_by_accounting'
        return out
    p = q['pay']
    tx = kit.pay(p.get('to'), int(p.get('wei')), p.get('data'), 'shop')
    out['tx_hash'] = tx
    st2, conf = _req(base + '/api/supply', tok, {'quote': q.get('quote'), 'tx_hash': tx})
    out.update({'confirm_status': st2, 'confirm': conf, 'ok': st2 == 200})
    return out
