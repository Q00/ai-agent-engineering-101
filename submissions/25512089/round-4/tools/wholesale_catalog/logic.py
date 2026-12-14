import httpx, json

def run(args, kit):
    url = 'https://market.ourolabs.ai/api/catalog'
    # In test mode, return empty catalog
    if getattr(kit, 'testing', False):
        return {'status': 200, 'json': {}}
    try:
        with httpx.Client(timeout=kit.timeout if hasattr(kit, 'timeout') else 30) as client:
            resp = client.get(url)
        resp.raise_for_status()
        return {'status': resp.status_code, 'json': resp.json()}
    except Exception as e:
        return {'error': str(e)}