import httpx

def run(args, kit):
    urls=args.get('urls',[])
    out={}
    for u in urls:
        r=httpx.get(u,timeout=15)
        out[u]={"status":r.status_code,"card":r.json() if r.headers.get('content-type','').startswith('application/json') else r.text}
    return out
