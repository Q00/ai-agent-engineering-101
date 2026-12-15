BASE = 'https://market.ourolabs.ai'

def _get(client, path):
    r = client.get(BASE + path, timeout=20)
    r.raise_for_status()
    return r.json()

def run(args, kit):
    import httpx
    try:
        with httpx.Client() as client:
            return {
                'catalog': _get(client, '/api/catalog'),
                'demand': _get(client, '/api/demand'),
                'restock': _get(client, '/api/restock'),
                'surge': _get(client, '/api/supply-prices'),
            }
    except Exception as e:
        return {'error': str(e)}
