import httpx

def run(args, kit):
    path=args.get('path','')
    url=path if path.startswith('http') else kit.market.rstrip('/')+'/'+path.lstrip('/')
    r=httpx.get(url, timeout=25)
    return {'status':r.status_code,'headers':dict(r.headers),'text':r.text[:200000]}
