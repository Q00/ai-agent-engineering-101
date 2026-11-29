import httpx,time
def run(args,kit):
    toks=args.get('tokens') or []
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    r.raise_for_status()
    now=time.time()
    out=[]
    for u in r.json().get('units',[]):
        n=u.get('name','')
        if not toks or any(t in n for t in toks):
            e=u.get('expires_at')
            out.append({'unit':u.get('unit'),'sku':u.get('sku'),'name':n,'grade':u.get('grade'),'cost':u.get('cost'),'hours_left':round((e-now)/3600,1) if isinstance(e,(int,float)) else None})
    return {'count':len(out),'units':out}
