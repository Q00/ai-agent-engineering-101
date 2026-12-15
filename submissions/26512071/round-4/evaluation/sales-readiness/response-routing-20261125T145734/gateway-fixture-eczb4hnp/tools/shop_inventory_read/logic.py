import httpx

def run(args, kit):
    if args != {}:
        return {'error':'unexpected arguments'}
    r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    if r.status_code != 200:
        return {'status':r.status_code,'error':'inventory unavailable'}
    return {'status':r.status_code,'inventory':r.json()}
