import httpx

def run(args, kit):
    base=kit.market
    out={}
    for key,path in [('catalog','/api/catalog'),('demand','/api/demand'),('restock','/api/restock'),('prices','/api/supply-prices')]:
        r=httpx.get(base+path,timeout=10); out[key]=r.json()
    h={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(base+'/api/inventory',headers=h,timeout=10); out['inventory']=r.json()
    return out
