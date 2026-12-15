import httpx

def run(args, kit):
    op=args.get('op','inventory')
    paths={'catalog':'/api/catalog','demand':'/api/demand','restock':'/api/restock','prices':'/api/supply-prices','inventory':'/api/inventory'}
    h={'authorization':'Bearer '+kit.token('shop')}
    if op in paths:
        r=httpx.get(kit.market+paths[op],headers=h,timeout=30)
        return {'status':r.status_code,'body':r.json()}
    if op=='buy':
        sku=args['sku']; qty=int(args['qty'])
        r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty},headers=h,timeout=30)
        if r.status_code!=402: return {'status':r.status_code,'body':r.text}
        q=r.json(); p=q['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),'shop')
        r2=httpx.post(kit.market+'/api/supply',json={'quote':q['quote'],'tx_hash':tx},headers=h,timeout=90)
        return {'quote':q,'tx_hash':tx,'status':r2.status_code,'body':r2.json()}
    return {'error':'unknown op'}
