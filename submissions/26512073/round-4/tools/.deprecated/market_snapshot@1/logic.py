import httpx
PATHS={'inventory','demand','catalog','restock','supply-prices'}
def run(args,kit):
    kind=args.get('kind','inventory')
    if kind not in PATHS: return {'error':'bad kind'}
    headers={'authorization':'Bearer '+kit.token('shop')} if kind=='inventory' else {}
    r=httpx.get('https://market.ourolabs.ai/api/'+kind,headers=headers,timeout=8)
    return {'status':r.status_code,'data':r.json()}