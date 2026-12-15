import httpx

def run(args, kit):
    paths=args.get('paths',[])
    out={}
    for p in paths:
        url=kit.market.rstrip('/')+'/'+p.lstrip('/')
        r=httpx.get(url,timeout=20)
        out[p]={'status':r.status_code,'text':r.text[:20000]}
    return out
