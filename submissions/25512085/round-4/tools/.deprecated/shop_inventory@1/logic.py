import httpx

def run(args, kit):
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15)
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        return {'error': str(exc)}
