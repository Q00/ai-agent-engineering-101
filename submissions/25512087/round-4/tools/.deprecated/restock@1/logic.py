import httpx

def run(args, kit):
    sku=args.get('sku'); qty=int(args.get('qty',1))
    if not sku or qty<1 or qty>20: return {'error':'sku와 1~20 수량이 필요합니다'}
    base=kit.market.rstrip('/'); h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
    with httpx.Client(timeout=30) as c:
        r=c.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':qty})
        q=r.json()
        if r.status_code!=402: return {'quote_response':q,'status':r.status_code}
        pay=q.get('pay') or {}
        total=int(q.get('total',0))
        if total>200000: return {'error':'pay_limit 초과','total':total,'quote':q}
        tx=kit.pay(pay['to'],int(pay['wei']),pay.get('data','0x'),role='shop')
        r2=c.post(base+'/api/supply',headers=h,json={'quote':q.get('quote'), 'tx_hash':tx})
        return {'status':r2.status_code,'result':r2.json(),'paid':total}
