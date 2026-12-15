import httpx

def run(args,kit):
    allowed={'/api/inventory','/api/catalog','/api/demand','/api/restock','/api/supply-prices','/api/chain','/api/board','/api/ledger','/api/orders','/api/shops','/api/forum','/api/me'}
    paths=args.get('paths',['/api/inventory'])
    out={}
    with httpx.Client(timeout=20) as c:
        for path in paths:
            if path.split('?')[0] not in allowed: raise ValueError('invalid path')
            r=c.get(kit.market.rstrip('/')+path,headers={'Authorization':'Bearer '+kit.token('shop')})
            try: body=r.json()
            except Exception: body=r.text
            out[path]={'status':r.status_code,'body':body}
    return out