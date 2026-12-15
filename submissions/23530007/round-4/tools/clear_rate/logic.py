import json, os, time, httpx

def _priv(now):
    out = []
    try:
        for ln in open('state/sales_private.jsonl', encoding='utf-8'):
            try:
                r = json.loads(ln)
                d = r.get('data') or {}
                if r.get('kind') != 'settle' or not d.get('sku'):
                    continue
                ts = float(r.get('ts') or now)
                if now - ts <= 6 * 3600:
                    out.append((r.get('seq'), d.get('sku')))
            except Exception:
                pass
    except Exception:
        pass
    return out

def run(args, kit):
    if kit.testing:
        p = _priv(time.time())
        return {'ok': True, 'testing': True, 'private6': len(p)}
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    inv = httpx.get(kit.market + '/api/inventory', headers=h, timeout=30).json()
    held = {}
    for u in inv.get('units') or []:
        held[u.get('sku')] = held.get(u.get('sku'), 0) + 1
    led = httpx.get(kit.market + '/api/ledger?after=-500', timeout=30).json()
    if isinstance(led, dict):
        led = led.get('rows') or []
    now = time.time()
    sold, seen = {}, set()
    for r in led:
        d = r.get('data') or {}
        if r.get('kind') != 'settle' or not str(d.get('shop', '')).startswith(kit.shop_url.rstrip('/')):
            continue
        if 'sealed' in d:
            continue
        try:
            ts = float(r.get('ts'))
        except Exception:
            ts = now
        if now - ts <= 6 * 3600:
            sold[d.get('sku')] = sold.get(d.get('sku'), 0) + 1
            seen.add(r.get('seq'))
    np = 0
    for sq, sku in _priv(now):
        if sq in seen:
            continue
        seen.add(sq)
        sold[sku] = sold.get(sku, 0) + 1
        np += 1
    out = {s: {'sold6': sold.get(s, 0), 'held': n} for s, n in held.items()}
    with open('state/clear_rate.json.tmp', 'w') as f:
        json.dump(out, f)
    os.replace('state/clear_rate.json.tmp', 'state/clear_rate.json')
    return {'ok': True, 'skus': len(out), 'sold_skus': len(sold), 'private6': np}
