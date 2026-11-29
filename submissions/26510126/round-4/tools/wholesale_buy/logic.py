import httpx

def run(args,kit):
 c=httpx.Client(timeout=15); b=kit.market; h={'authorization':'Bearer '+kit.token('shop')}
 if args.get('quote') and args.get('pay'):
  p=args['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
  r=c.post(b+'/api/supply',json={'quote':args['quote'],'tx_hash':tx},headers=h)
  return {'status':r.status_code,'confirmation':r.json()}
 if args.get('sku'):
  r=c.post(b+'/api/supply',json={'sku':args['sku'],'qty':int(args.get('qty',1))},headers=h)
  return {'status':r.status_code,'quote_response':r.json()}
 return {'restock':c.get(b+'/api/restock').json(),'prices':c.get(b+'/api/supply-prices').json()}
