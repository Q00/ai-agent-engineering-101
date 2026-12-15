import httpx

def run(args, kit):
    paths=args.get('paths',[]); query=args.get('query',{})
    h={'authorization':'Bearer '+kit.token('shop')}
    out={}
    for p in paths:
        r=httpx.get(kit.market.rstrip('/')+p,headers=h,params=query,timeout=20)
        try: body=r.json()
        except Exception: body=r.text[:20000]
        out[p]={'status':r.status_code,'body':body}
    return out
