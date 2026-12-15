import httpx,time

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=35) as c:
  def post(obj):
   for i in range(4):
    r=c.post(kit.market+'/api/supply',json=obj,headers=h)
    if r.status_code!=429:return r
    time.sleep(min(10,float(r.json().get('wait',3))+0.5))
   return r
  if args.get('quote') and args.get('tx_hash'):
   r=post({'quote':args['quote'],'tx_hash':args['tx_hash']});return {'status':r.status_code,'body':r.json(),'tx_hash':args['tx_hash'],'quote_id':args['quote']}
  qty=int(args.get('qty',1))
  if not 1<=qty<=20:return {'error':'invalid qty'}
  r=post({'sku':args['sku'],'qty':qty});q=r.json()
  if r.status_code!=402 or args.get('quote_only'):return {'status':r.status_code,'body':q}
  if int(q['total'])>int(args.get('max_total',0)):return {'error':'상한 초과','quote':q}
  units=q.get('units',[]);now=time.time()
  if len(units)!=qty or any(u.get('grade') not in ('A','B') or (u.get('expires_at') is not None and u['expires_at']-now<86400) for u in units):return {'error':'신선하지 않은 견적','quote':q}
  if int(q['total'])>int(args.get('fresh_budget',0)):return {'error':'신선 자본 한도 초과','quote':q}
  p=q['pay'];tx=kit.pay(p['to'],int(p['wei']),p['data'],role='shop')
  for i in range(5):
   s=post({'quote':q['quote'],'tx_hash':tx});body=s.json()
   if s.status_code!=402 or 'not on chain' not in str(body):break
   time.sleep(3)
  return {'status':s.status_code,'body':body,'tx_hash':tx,'quote':q}
