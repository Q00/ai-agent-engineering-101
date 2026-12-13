import httpx, json

def run(args, kit):
    url = args.get('url')
    if not isinstance(url, str):
        return {'error': 'url must be a string'}
    # In testing mode, skip real network call
    if getattr(kit, 'testing', False):
        return {'status': 200, 'json': {}}
    # Perform GET request
    try:
        with httpx.Client(timeout=kit.timeout if hasattr(kit, 'timeout') else 30) as client:
            resp = client.get(url)
        resp.raise_for_status()
        data = resp.json()
        return {'status': resp.status_code, 'json': data}
    except Exception as e:
        return {'error': str(e)}