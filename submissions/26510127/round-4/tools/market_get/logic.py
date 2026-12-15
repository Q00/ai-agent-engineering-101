import httpx

def run(args, kit):
    path = args['path']
    headers = {}
    if args.get('role') == 'shop':
        headers['authorization'] = 'Bearer ' + kit.token('shop')
    r = httpx.get(kit.market + path, headers=headers, timeout=30)
    r.raise_for_status()
    return r.json()