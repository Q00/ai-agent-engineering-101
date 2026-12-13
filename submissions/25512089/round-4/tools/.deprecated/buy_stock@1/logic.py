import httpx

def run(args, kit):
    sku=args['sku']; qty=int(args.get('qty',1)); max_cost=int(args['max_cost']); target=int(args.get('target_price',0))
    h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
    with httpx.Client(base_url=kit.market,timeout=30) as c:
        r=c.post('/api/supply',headers=h,json={'sku':sku,'qty':qty})
        if r.status_code!=402:
            return {'status':r.status_code,'json':r.json()}
        q=r.json(); total=int(q.get('total',10**18))
        if total>max_cost or (target and total>=target):
            return {'bought':False,'reason':'마진 부족','quote':q,'total':total,'target_price':target}
        p=q.get('pay',{})
        tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
        r2=c.post('/api/supply',headers=h,json={'quote':q.get('quote'),'tx_hash':tx})
        return {'bought':r2.is_success,'total':total,'tx_hash':tx,'result':r2.json()}
