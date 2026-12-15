import httpx

def run(args, kit):
    base=kit.market
    paths=['/api/catalog','/api/demand','/api/supply-prices','/api/restock']
    out={}
    with httpx.Client(timeout=15) as c:
        for p in paths:
            r=c.get(base+p)
            out[p]=r.json()
    return out
