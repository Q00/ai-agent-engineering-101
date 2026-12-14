import httpx,time

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}; base=kit.market.rstrip('/')
 if args.get('op','inventory')=='inventory':
  r=httpx.get(base+'/api/inventory',headers=h,timeout=20)
  try:b=r.json()
  except:b=r.text
  return {'status':r.status_code,'body':b}
 try: qty=int(args['qty'])
 except:return {'ok':False,'error':'수량은 정수여야 합니다.'}
 if qty<1 or qty>4:return {'ok':False,'error':'품목당 수량은 1~4개만 허용합니다.'}
 r=httpx.post(base+'/api/supply',headers=h,json={'sku':args['sku'],'qty':qty},timeout=20)
 if r.status_code!=402:return {'status':r.status_code,'body':r.text}
 q=r.json(); p=q.get('pay',{}); quote=q.get('quote',{})
 k=next((x for x in ('expires_at','valid_until','expires') if x in quote),None)
 if k is None:return {'ok':False,'error':'만료 시각 없는 견적은 결제하지 않습니다.'}
 try:
  exp=float(quote[k]); exp=exp/1000 if exp>100000000000 else exp
  if time.time()>=exp:return {'ok':False,'error':'만료된 견적에는 송금하지 않습니다.'}
  wei=int(p['wei'])
 except:return {'ok':False,'error':'견적 또는 결제 정보가 올바르지 않습니다.'}
 if int(quote.get('total_wei',wei))!=wei:return {'ok':False,'error':'견적 금액과 결제액이 다릅니다.'}
 tx=kit.pay(p['to'],wei,p.get('data','0x'),role='shop')
 z=httpx.post(base+'/api/supply',headers=h,json={'quote':quote,'tx_hash':tx},timeout=20)
 try:body=z.json()
 except:body=z.text
 return {'status':z.status_code,'quote':q,'body':body}
