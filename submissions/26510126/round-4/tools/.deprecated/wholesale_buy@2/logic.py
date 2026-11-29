import httpx,json

def run(args,kit):
 c=httpx.Client(timeout=15); b=kit.market; h={'authorization':'Bearer '+kit.token('shop')}
 out={}
 for k,p in [('demand','/api/demand'),('prices','/api/supply-prices'),('restock','/api/restock')]:
  r=c.get(b+p); out[k]=r.json()
 if args.get('sku'):
  qty=int(args.get('qty',1)); r=c.post(b+'/api/supply',json={'sku':args['sku'],'qty':qty},headers=h)
  out['quote_response']=r.json()
  if r.status_code==402:
   x=r.json(); pay=x['pay']; tx=kit.pay(pay['to'],int(pay['wei']),pay.get('data','0x'),role='shop')
   r2=c.post(b+'/api/supply',json={'quote':x['quote'],'tx_hash':tx},headers=h)
   out['confirmation']=r2.json()
 open('wholesale_result.json','w').write(json.dumps(out,ensure_ascii=False))
 return out
