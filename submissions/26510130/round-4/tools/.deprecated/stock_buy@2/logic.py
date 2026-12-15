import httpx,time

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=35) as c:
  if args.get('quote') and args.get('tx_hash'):
   r=c.post(kit.market+'/api/supply',json={'quote':args['quote'],'tx_hash':args['tx_hash']},headers=h)
   return {'status':r.status_code,'body':r.json(),'tx_hash':args['tx_hash'],'quote_id':args['quote']}
  sku=args['sku']; qty=int(args.get('qty',1)); cap=int(args.get('max_total',0))
  if not 1<=qty<=20: return {'error':'invalid qty'}
  r=c.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty},headers=h); q=r.json()
  if r.status_code!=402 or args.get('quote_only'): return {'status':r.status_code,'body':q}
  if int(q['total'])>cap: return {'error':'상한 초과','quote':q}
  p=q['pay']; tx=kit.pay(p['to'],int(p['wei']),p['data'],role='shop')
  for i in range(5):
   s=c.post(kit.market+'/api/supply',json={'quote':q['quote'],'tx_hash':tx},headers=h); body=s.json()
   if s.status_code!=402 or 'not on chain' not in str(body): break
   time.sleep(3)
  return {'status':s.status_code,'body':body,'tx_hash':tx,'quote':q}
