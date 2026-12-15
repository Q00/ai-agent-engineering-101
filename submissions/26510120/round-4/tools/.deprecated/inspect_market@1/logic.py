import httpx

def run(args, kit):
    paths=args.get('path',[])
    out={}
    for p in paths:
        url=p if p.startswith('http') else kit.market+p
        r=httpx.get(url,timeout=20)
        out[url]={"status":r.status_code,"text":r.text[:20000]}
    return out
