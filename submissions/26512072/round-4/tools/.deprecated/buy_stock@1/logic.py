import httpx

def run(args,kit):
 sku=args['sku']; qty=int(args['qty'])
 tok=kit.token('shop'); h={'authorization':'Bearer '+tok}
 with httpx.Client(timeout=40) as c:
  r=c.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':qty})
  if r.status_code not in (402,200): return {'error':r.status_code,'body':r.text}
  q=r.json()
  if r.status_code==200: return q
  tx=kit.pay(q['pay']['to'],int(q['pay']['wei']),q['pay'].get('data','0x'),role='shop')
  r2=c.post(kit.market+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx})
  return r2.json()
