import json,httpx
def run(args,kit):
 s=args.get('skus');q=args.get('qty');live=args.get('live',False)
 if not isinstance(s,list) or len(s)!=1 or not isinstance(s[0],str) or not isinstance(q,int) or isinstance(q,bool) or not 1<=q<=20:return {'ok':False,'error':'invalid sku or qty'}
 h={'authorization':'Bearer '+kit.token('shop')};body={'sku':s[0],'qty':q}
 if not live:
  if kit.testing:return {'ok':True,'mode':'quote','status':402,'json':{}}
  r=httpx.post(kit.market+'/api/supply',json=body,headers=h,timeout=20)
  try:x=r.json()
  except:x={}
  return {'ok':True,'mode':'quote','status':r.status_code,'json':x}
 try:a=json.loads(args.get('owner_authorization',''))
 except:a={}
 cap=a.get('max_total');sale=args.get('expected_sale_price')
 if a.get('approved') is not True or a.get('sku') not in (None,s[0]) or a.get('qty') not in (None,q) or not isinstance(cap,(int,float)) or not isinstance(sale,(int,float)):return {'ok':False,'error':'approval, cap, and sale required'}
 if kit.testing:return {'ok':True,'mode':'validated'}
 r=httpx.post(kit.market+'/api/supply',json=body,headers=h,timeout=20)
 try:x=r.json()
 except:return {'ok':False,'error':'invalid quote'}
 t=x.get('total');p=x.get('pay')
 if r.status_code!=402 or not isinstance(t,(int,float)) or t>cap or sale<=t*1.10 or not isinstance(p,dict) or not all(p.get(k) for k in ('to','wei','data')):return {'ok':False,'error':'quote validation failed','quote':x}
 tx=kit.pay(p['to'],int(p['wei']),p['data'],role='shop')
 z=httpx.post(kit.market+'/api/supply',json={'quote':x.get('quote'),'tx_hash':tx},headers=h,timeout=20)
 try:y=z.json()
 except:y={}
 return {'ok':z.status_code<300,'mode':'purchased','status':z.status_code,'tx_hash':tx,'json':y}
