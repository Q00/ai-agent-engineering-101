import httpx
def run(args, kit):
    r = httpx.get(kit.market + '/api/village', timeout=10)
    try:
        return r.json()
    except Exception:
        return {'status': r.status_code, 'text': r.text[:500]}
