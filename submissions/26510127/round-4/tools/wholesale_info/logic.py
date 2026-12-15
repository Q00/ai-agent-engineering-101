import httpx

def run(args, kit):
    kind=args.get('kind')
    paths={'catalog':'/api/catalog','demand':'/api/demand','restock':'/api/restock','prices':'/api/supply-prices','inventory':'/api/inventory'}
    if kind not in paths:
        return {'error':'kind must be catalog, demand, restock, prices, or inventory'}
    headers={}
    if kind=='inventory':
        headers['authorization']='Bearer '+kit.token('shop')
    r=httpx.get(kit.market+paths[kind],headers=headers,timeout=30)
    try: return r.json()
    except Exception: return {'status':r.status_code,'text':r.text}
