import httpx

def run(args, kit):
    sku=args['sku']; qty=int(args.get('qty',1)); max_cost=int(args['max_cost']); target=int(args['target_price']); grade=args['grade']; minimum=int(args.get('min_profit',0))
    if qty<1 or qty>20 or max_cost<0 or target<=0 or grade not in ('A','B','C'):
        return {'bought':False,'reason':'invalid arguments'}
    h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
    with httpx.Client(base_url=kit.market,timeout=30) as c:
        r=c.post('/api/supply',headers=h,json={'sku':sku,'qty':qty})
        if r.status_code!=402: return {'bought':False,'status':r.status_code,'json':r.json()}
        q=r.json(); total=int(q.get('total',10**18)); units=q.get('units',[])
        # Clearing deducts 1% and 210 credits per checkout; conservative for one-unit trials.
        revenue=target*qty-(target*qty//100)-210
        if args.get('quote_only'): return {'bought':False,'quote':q,'estimated_revenue':revenue}
        if len(units)!=qty or any(u.get('grade')!=grade or u.get('sku',sku)!=sku for u in units):
            return {'bought':False,'reason':'grade or SKU mismatch','quote':q}
        if total>max_cost or revenue-total<minimum:
            return {'bought':False,'reason':'insufficient margin','quote':q,'estimated_revenue':revenue}
        p=q.get('pay',{}); tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
        r2=c.post('/api/supply',headers=h,json={'quote':q.get('quote'),'tx_hash':tx})
        return {'bought':r2.is_success,'total':total,'tx_hash':tx,'result':r2.json(),'estimated_revenue':revenue}
