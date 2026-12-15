import httpx

def run(args, kit):
    out={}
    for p in args.get('path',[]):
        url=p if p.startswith('http') else kit.market+'/'+p.lstrip('/')
        r=httpx.get(url,timeout=20)
        out[url]={'status':r.status_code,'text':r.text[:20000]}
    return out
