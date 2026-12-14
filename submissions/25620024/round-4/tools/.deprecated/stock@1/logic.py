import httpx

def run(args,kit):
    h={'authorization':'Bearer '+kit.token('shop')}
    with httpx.Client(timeout=20) as c:
        if args.get('op','inventory')=='inventory':
            r=c.get(kit.market.rstrip('/')+'/api/inventory',headers=h)
            try: b=r.json()
            except: b=r.text
            return {'status':r.status_code,'body':b}
        r=c.post(kit.market.rstrip('/')+'/api/supply',headers=h,json={'sku':args['sku'],'qty':int(args['qty'])})
        if r.status_code!=402: return {'status':r.status_code,'body':r.text}
        q=r.json(); p=q['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
        z=c.post(kit.market.rstrip('/')+'/api/supply',headers=h,json={'quote':q,'tx_hash':tx})
        return {'status':z.status_code,'quote':q,'body':z.text}
