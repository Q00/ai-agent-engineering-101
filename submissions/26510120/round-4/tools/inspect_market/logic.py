import httpx

def run(args, kit):
    if 'search' in args:
        r=httpx.get(kit.market+'/api/catalog',timeout=20); r.raise_for_status()
        words=args['search'].lower().split()
        return [x for x in r.json() if all(w in x.get('name','').lower() for w in words)][:100]
    out={}
    for p in args.get('path',[]):
        url=p if p.startswith('http') else kit.market+'/'+p.lstrip('/')
        r=httpx.get(url,timeout=20)
        out[url]={'status':r.status_code,'text':r.text[:20000]}
    return out
