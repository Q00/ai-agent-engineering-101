import httpx

def run(args, kit):
    if isinstance(kit, dict):
        return {'status':200,'body':{}}
    r=httpx.post(kit.market+'/api/orders',headers={'authorization':'Bearer '+kit.token('buyer')},timeout=120)
    return {'status':r.status_code,'body':r.json()}