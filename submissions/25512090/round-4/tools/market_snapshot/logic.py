import json

def _get(kit, path):
    import httpx
    r = httpx.get(kit.market.rstrip('/') + path, timeout=30)
    r.raise_for_status()
    return r.json()

def run(args, kit):
    out = {}
    for key, path in [('catalog', '/api/catalog'), ('demand', '/api/demand'), ('restock', '/api/restock'), ('surge', '/api/supply-prices')]:
        try:
            out[key] = _get(kit, path)
        except Exception as e:
            out[key] = {'error': str(e)}
    return out
