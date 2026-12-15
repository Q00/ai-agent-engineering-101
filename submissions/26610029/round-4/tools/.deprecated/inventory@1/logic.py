import httpx

def run(args, kit):
    if kit.testing:
        return {'balance': 0, 'units': []}
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=25)
    try:
        return {'status': r.status_code, 'data': r.json()}
    except Exception:
        return {'status': r.status_code, 'text': r.text[:3000]}
