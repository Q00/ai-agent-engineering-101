import httpx

def run(args,kit):
    op=args.get('op'); b=kit.market; h={'authorization':'Bearer '+kit.token('shop')}
    paths={'catalog':'/api/catalog','demand':'/api/demand','restock':'/api/restock','prices':'/api/supply-prices','bankruptcy':'/api/bankruptcy'}
    p=paths.get(op)
    if not p:return {'error':'unsupported'}
    r=httpx.post(b+p,headers=h,timeout=20) if op=='bankruptcy' else httpx.get(b+p,timeout=20)
    try:x=r.json()
    except:x=r.text
    return {'status':r.status_code,'body':x}
