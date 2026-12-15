import httpx, time

def _units(kit):
    r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=30)
    r.raise_for_status()
    d = r.json()
    if isinstance(d, dict):
        if 'units' in d:
            return d['units']
        inv = d.get('inventory') or d.get('result') or {}
        if isinstance(inv, dict) and 'units' in inv:
            return inv['units']
    return []

def run(args, kit):
    sku = str(args.get('sku', ''))
    if kit.testing and args.get('test_units') is not None:
        units = args.get('test_units')
    else:
        units = _units(kit)
    keys = ('unit', 'sku', 'name', 'kind', 'cost', 'list_price', 'grade', 'expires_at', 'supplied_at')
    now = time.time()
    def live(u):
        if str(u.get('grade', '')).lower() == 'expired':
            return False
        try:
            return u.get('expires_at') is None or float(u.get('expires_at')) > now
        except (TypeError, ValueError):
            return False
    mine = [u for u in units if u.get('sku') == sku]
    out = [{k: u.get(k) for k in keys} for u in mine if live(u)]
    return {'sku': sku, 'count': len(out), 'expired': len(mine) - len(out), 'units': out}
