import httpx

def run(args, kit):
    u = str(args.get('url') or '/')
    if not u.startswith('http'):
        u = kit.market + u
    if not u.startswith(kit.market):
        return {'error': 'market only'}
    h = {}
    if args.get('auth'):
        h['authorization'] = 'Bearer ' + kit.token('shop')
    if kit.testing:
        return {'url': u}
    r = httpx.get(u, headers=h, timeout=15)
    n = int(args.get('n') or 3000)
    s = int(args.get('start') or 0)
    return {'status': r.status_code, 'len': len(r.text), 'body': r.text[s:s + n]}
