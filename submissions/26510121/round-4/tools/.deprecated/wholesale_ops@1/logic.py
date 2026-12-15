import httpx

def run(args,kit):
    op=args['op']; base=kit.market.rstrip('/'); h={'authorization':'Bearer '+kit.token('shop')}
    if op in ('catalog','demand','restock','prices'):
        path={'catalog':'catalog','demand':'demand','restock':'restock','prices':'supply-prices'}[op]
        r=httpx.get(base+'/api/'+path,timeout=20); return {'status':r.status_code,'body':r.json()}
    if op=='inventory':
        r=httpx.get(base+'/api/inventory',headers=h,timeout=20); return {'status':r.status_code,'body':r.json()}
    if op=='quote':
        r=httpx.post(base+'/api/supply',headers=h,json={'sku':args['sku'],'qty':args['qty']},timeout=20); return {'status':r.status_code,'body':r.json()}
    if op=='pay':
        q=args['quote']; p=q['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
        r=httpx.post(base+'/api/supply',headers=h,json={'quote':q,'tx_hash':tx},timeout=60)
        return {'status':r.status_code,'tx_hash':tx,'body':r.json()}
