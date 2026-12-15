import httpx

def run(args, kit):
    r=httpx.get(kit.market+'/api/catalog',timeout=15)
    r.raise_for_status()
    return r.json()
