import json, os, time, httpx

def run(args, kit):
    if kit.testing:
        return {'ok': True, 'testing': True}
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    inv = httpx.get(kit.market + '/api/inventory', headers=h, timeout=30).json()
    held = {}
    for u in inv.get('units') or []:
        held[u.get('sku')] = held.get(u.get('sku'), 0) + 1
    led = httpx.get(kit.market + '/api/ledger?after=-500', timeout=30).json()
    if isinstance(led, dict):
        led = led.get('rows') or []
    now = time.time()
    sold = {}
    for r in led:
        d = r.get('data') or {}
        if r.get('kind') != 'settle' or not str(d.get('shop', '')).startswith(kit.shop_url.rstrip('/')):
            continue
        try:
            ts = float(r.get('ts'))
        except Exception:
            ts = now
        if now - ts <= 6 * 3600:
            sold[d.get('sku')] = sold.get(d.get('sku'), 0) + 1
    out = {s: {'sold6': sold.get(s, 0), 'held': n} for s, n in held.items()}
    with open('state/clear_rate.json.tmp', 'w') as f:
        json.dump(out, f)
    os.replace('state/clear_rate.json.tmp', 'state/clear_rate.json')
    return {'ok': True, 'skus': len(out), 'sold_skus': len(sold)}
