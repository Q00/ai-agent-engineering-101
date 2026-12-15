import httpx

def run(args, kit):
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=25)
    try:
        body = r.json()
    except Exception:
        body = r.text[:5000]
    return {'status': r.status_code, 'body': body}
