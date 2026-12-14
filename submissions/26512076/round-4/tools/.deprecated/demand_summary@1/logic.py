import httpx,json

def trim(x,n):
    if isinstance(x,list): return {'count':len(x),'sample':x[:n]}
    if isinstance(x,dict): return {k:trim(v,n) if isinstance(v,(list,dict)) else v for k,v in x.items()}
    return x

def run(args,kit):
    out={}
    with httpx.Client(timeout=12) as c:
        for p in ['/api/demand','/api/supply-prices','/api/catalog','/api/restock']:
            r=c.get(kit.market+p); out[p]={'status':r.status_code,'data':trim(r.json(),int(args.get('limit',5)))}
    return json.dumps(out,ensure_ascii=True)
