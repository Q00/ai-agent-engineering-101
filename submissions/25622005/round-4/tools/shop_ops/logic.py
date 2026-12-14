import httpx, time

def run(args, kit):
    base=kit.market; op=args.get('op'); h={'authorization':'Bearer '+kit.token('shop')}
    if op in ('catalog','demand','restock'):
        path={'catalog':'/api/catalog','demand':'/api/demand','restock':'/api/restock'}[op]
        return httpx.get(base+path,timeout=30).json()
    if op=='inventory':
        data=httpx.get(base+'/api/inventory',headers=h,timeout=30).json()
        if not args.get('include_cert') and isinstance(data,dict) and isinstance(data.get('units'),list):
            units=[]
            for u in data['units']:
                u2={k:v for k,v in u.items() if k!='cert'}
                units.append(u2)
            data['unit_count']=len(units)
            data['units']=units
        return data
    if op=='supply':
        sku=args['sku']; qty=int(args['qty'])
        if qty>5: return {'error':'supply quantity cannot exceed 5'}
        r=httpx.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':qty},timeout=30)
        if r.status_code!=402: return {'status':r.status_code,'body':r.json()}
        q=r.json(); p=q['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
        return httpx.post(base+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx},timeout=60).json()
    if op=='checkout':
        payload={'id':args.get('id',args.get('task',str(time.time_ns()))),'shop':kit.name,'shop_url':kit.shop_url,'item':args['item'],'price':int(args['price']),'task':args.get('task',str(time.time_ns())),'currency':'credits','iat':int(time.time()),'unit':args['unit']}
        for k in ('cert','claim','warranty_hours','private'):
            if k in args and args[k] is not None: payload[k]=args[k]
        return {'checkout_jwt':kit.sign_jwt(payload,'shop'),'payload':payload}
    if op=='settle':
        body={k:args[k] for k in ('order','checkout_jwt','checkout_mandate','payment_mandate') if k in args}
        r=httpx.post(base+'/api/settle',headers=h,json=body,timeout=90); return {'status':r.status_code,'body':r.json()}
    return {'error':'unknown op'}
