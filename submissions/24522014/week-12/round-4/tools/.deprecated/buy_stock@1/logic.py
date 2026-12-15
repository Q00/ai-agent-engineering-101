import httpx

def run(args,kit):
    sku=args['sku']; qty=int(args.get('qty',1))
    if qty<1 or qty>20: raise ValueError('qty must be 1..20')
    h={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':qty},timeout=15)
    if r.status_code!=402: return {'status':r.status_code,'body':r.json()}
    q=r.json(); p=q['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
    r2=httpx.post(kit.market+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx},timeout=15)
    return r2.json()
