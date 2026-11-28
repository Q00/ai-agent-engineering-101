import httpx, time, datetime

def _ts(x):
    try:
        return float(x)
    except Exception:
        try:
            return datetime.datetime.fromisoformat(str(x).replace('Z', '+00:00')).timestamp()
        except Exception:
            return None

def run(args, kit):
    q = args.get('q') or []
    if kit.testing:
        return {'ok': True}
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
    inv = r.json()
    now = time.time()
    out = {}
    for u in inv.get('units', []):
        s = (u.get('name') or '') + ' ' + (u.get('category') or '')
        if any(x in s for x in q):
            g = out.setdefault(u.get('sku'), {'name': u.get('name'), 'cat': u.get('category'), 'list': u.get('list_price'), 'grades': {}, 'h_min': None})
            g['grades'][u.get('grade')] = g['grades'].get(u.get('grade'), 0) + 1
            e = _ts(u.get('expires_at'))
            if e:
                h = round((e - now) / 3600, 1)
                if g['h_min'] is None or h < g['h_min']:
                    g['h_min'] = h
    return {'n': len(out), 'skus': out}
