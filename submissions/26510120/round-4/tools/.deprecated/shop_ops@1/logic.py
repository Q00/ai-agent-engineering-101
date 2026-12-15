import httpx, json

def run(args, kit):
    op=args.get('op','status')
    h={'authorization':'Bearer '+kit.token('shop')}
    if op=='status':
        r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=30)
        return r.json()
    if op=='demand':
        return httpx.get(kit.market+'/api/demand',timeout=30).json()
    if op=='prices':
        return httpx.get(kit.market+'/api/supply-prices',timeout=30).json()
    if op=='supply':
        sku=args['sku']; qty=int(args.get('qty',1))
        r=httpx.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':qty},timeout=30)
        first=r.json()
        if r.status_code!=402: return {'quote_response':first}
        p=first['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),'shop')
        r2=httpx.post(kit.market+'/api/supply',headers=h,json={'quote':first['quote'],'tx_hash':tx},timeout=120)
        return {'quote':first,'tx_hash':tx,'confirmation':r2.json()}
    if op=='checkout':
        payload={'id':args.get('id',args.get('task','sale')),'shop':kit.name,'shop_url':kit.shop_url,'item':args['sku'],'price':int(args['price']),'task':args.get('task','sale-'+args['sku']),'currency':'credits','iat':args.get('iat',0),'unit':args['unit']}
        for k in ('claim','warranty_hours','private'):
            if k in args: payload[k]=args[k]
        return {'checkout_jwt':kit.sign_jwt(payload,'shop'),'payload':payload}
    return {'error':'unknown op'}
