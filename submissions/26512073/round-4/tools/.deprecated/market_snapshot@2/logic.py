import httpx
PATHS={'inventory','demand','catalog','restock','supply-prices'}
def filtered(rows,q):
    return [r for r in rows if any(q.casefold() in str(r.get(k,'')).casefold() for k in ('name','sku'))]
def run(args,kit):
    kind=args.get('kind','inventory')
    if kind not in PATHS: return {'error':'bad kind'}
    headers={'authorization':'Bearer '+kit.token('shop')} if kind=='inventory' else {}
    r=httpx.get('https://market.ourolabs.ai/api/'+kind,headers=headers,timeout=8)
    data=r.json()
    if kind=='catalog' and isinstance(data,list) and args.get('match'): data=filtered(data,args['match'])
    return {'status':r.status_code,'data':data}