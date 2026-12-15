import httpx

def run(args, kit):
    base=kit.market.rstrip('/')
    headers={'authorization':'Bearer '+kit.token('shop')}
    paths=['/api/catalog','/api/demand','/api/restock','/api/supply-prices','/api/inventory']
    out={}
    with httpx.Client(timeout=20) as c:
        for p in paths:
            h=headers if p=='/api/inventory' else {}
            r=c.get(base+p,headers=h)
            try: body=r.json()
            except: body=r.text
            out[p]={'status':r.status_code,'body':body}
    return out
