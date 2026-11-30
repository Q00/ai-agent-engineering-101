import httpx

def run(args,kit):
 sku=args['sku']; qty=int(args.get('qty',1)); cap=int(args.get('max_total',0))
 if not 1<=qty<=20: return {'error':'invalid qty'}
 h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=35) as c:
  r=c.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty},headers=h)
  q=r.json()
  if r.status_code!=402 or args.get('quote_only'): return {'status':r.status_code,'body':q}
  if int(q['total'])>cap: return {'error':'상한 초과', 'quote':q}
  p=q['pay']; tx=kit.pay(p['to'],int(p['wei']),p['data'],role='shop')
  s=c.post(kit.market+'/api/supply',json={'quote':q['quote'],'tx_hash':tx},headers=h)
  return {'status':s.status_code,'body':s.json(),'tx_hash':tx,'quote':q}
