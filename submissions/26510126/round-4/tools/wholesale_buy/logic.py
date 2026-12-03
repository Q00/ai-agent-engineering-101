import httpx

def run(args, kit):
    sku=args['sku']; qty=int(args.get('qty',1))
    base=kit.market
    h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
    with httpx.Client(timeout=kit.testing and 10 or 30) as c:
        r=c.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':qty})
        if r.status_code != 402:
            return {'status':r.status_code,'body':r.text}
        q=r.json(); p=q['pay']
        tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),'shop')
        r2=c.post(base+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx})
        return {'quote':q,'tx_hash':tx,'confirmation':r2.json() if r2.headers.get('content-type','').startswith('application/json') else r2.text}
