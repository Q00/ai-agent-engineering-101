import httpx

def run(args, kit):
    path = args.get('path', '/api/inventory')
    h = {'authorization': 'Bearer ' + kit.token('shop')} if args.get('auth', True) else {}
    r = httpx.get(kit.market + path, headers=h, timeout=15)
    return {'status': r.status_code, 'text': r.text[:int(args.get('length', 5000))]}
