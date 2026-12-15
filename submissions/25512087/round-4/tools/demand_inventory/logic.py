import httpx

def run(args, kit):
    b=kit.market.rstrip('/'); h={'authorization':'Bearer '+kit.token('shop')}
    out={}
    with httpx.Client(timeout=20) as c:
        for p in ['/api/demand','/api/inventory','/api/restock','/api/supply-prices']:
            r=c.get(b+p,headers=h if p=='/api/inventory' else {})
            try: x=r.json()
            except: x=r.text
            if p=='/api/inventory' and isinstance(x,dict):
                x={'balance':x.get('balance'),'restock':x.get('restock'),'surge':x.get('surge'),'units':x.get('units',[])}
            out[p]=x
    return out
