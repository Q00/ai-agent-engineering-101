import httpx

def run(args,kit):
    h={'authorization':'Bearer '+kit.token('shop')}
    base=kit.market.rstrip('/')
    with httpx.Client(timeout=20) as c:
        if args.get('op','inventory')=='inventory':
            r=c.get(base+'/api/inventory',headers=h)
            try: b=r.json()
            except: b=r.text
            return {'status':r.status_code,'body':b}
        r=c.post(base+'/api/supply',headers=h,json={'sku':args['sku'],'qty':int(args['qty'])})
        if r.status_code!=402: return {'status':r.status_code,'body':r.text}
        q=r.json(); p=q['pay']
        tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
        z=c.post(base+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx})
        try: body=z.json()
        except: body=z.text
        return {'status':z.status_code,'quote':q,'body':body}
