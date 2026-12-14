import httpx,time,json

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
 issued=time.time()
 r=httpx.post(base+'/api/supply',headers=h,json={'sku':args['sku'],'qty':qty},timeout=20)
 if r.status_code!=402:return {'status':r.status_code,'body':r.text}
 q=r.json(); p=q.get('pay',{}); quote=q.get('quote',{})
 if isinstance(quote,str):
  try: quote=json.loads(quote)
  except: quote={}
 def find(obj):
  if isinstance(obj,dict):
   for k in ('expires_at','valid_until','expires','expiry'):
    if k in obj:return obj[k]
   for v in obj.values():
    x=find(v)
    if x is not None:return x
  return None
 rawexp=find(q)
 try:
  exp=float(rawexp) if rawexp is not None else issued+120
  if exp>100000000000: exp/=1000
  if time.time()>=exp:return {'ok':False,'error':'만료된 견적에는 송금하지 않습니다.'}
  wei=int(p['wei']); to=p['to']; data=p.get('data','0x')
 except:return {'ok':False,'error':'견적 또는 결제 정보가 올바르지 않습니다.'}
 try: total=int(quote.get('total_wei',q.get('total_wei',wei)))
 except:return {'ok':False,'error':'견적 금액이 올바르지 않습니다.'}
 if total!=wei:return {'ok':False,'error':'견적 금액과 결제액이 다릅니다.'}
 if not to:return {'ok':False,'error':'수신자가 없습니다.'}
 tx=kit.pay(to,wei,data,role='shop')
 z=httpx.post(base+'/api/supply',headers=h,json={'quote':quote,'tx_hash':tx},timeout=20)
 try:body=z.json()
 except:body=z.text
 return {'status':z.status_code,'quote':q,'body':body}
