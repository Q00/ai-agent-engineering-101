import httpx,json
def run(args,kit):
    out={'name':kit.name,'shop_url':kit.shop_url,'market':kit.market,'address':kit.address('shop'),'testing':kit.testing}
    urls=args.get('urls') or [kit.shop_url]
    checks=[]
    for u in urls:
        u=u.rstrip('/')
        rec={'url':u}
        for path in ('/.well-known/agent-card.json','/.well-known/acp.json'):
            try:
                r=httpx.get(u+path,timeout=10)
                rec[path]={'status':r.status_code,'len':len(r.text),'head':r.text[:120]}
            except Exception as e:
                rec[path]={'error':type(e).__name__+': '+str(e)[:120]}
        checks.append(rec)
    out['checks']=checks
    return out
