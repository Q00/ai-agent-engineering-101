import httpx

def run(args,kit):
    op=args.get('op','catalog')
    path={'catalog':'/api/catalog','demand':'/api/demand','prices':'/api/supply-prices','restock':'/api/restock'}.get(op,'/api/catalog')
    with httpx.Client(timeout=15) as c:
        r=c.get(kit.market.rstrip('/')+path)
        try: b=r.json()
        except: b=r.text
    return {'status':r.status_code,'body':b}
