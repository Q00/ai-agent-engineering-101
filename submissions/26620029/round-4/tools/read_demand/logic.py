import httpx

def run(args, kit):
    r=httpx.get(kit.market+'/api/demand', timeout=10)
    return r.json()
