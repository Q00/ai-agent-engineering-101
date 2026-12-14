import re,httpx

def validate(q,c,cap):
 t=q['total']; p=q['pay']; w=int(p['wei']); to=p['to']; d=p['data']
 if type(t)!=int or not 0<t<=min(cap,500000) or w!=t*int(c['credit_wei']) or int(c['credit_wei'])<=0 or not re.fullmatch(r'0x[0-9a-fA-F]{40}',to) or to.lower()!=c['market_address'].lower() or not re.fullmatch(r'0x(?:[0-9a-fA-F]{2})*',d) or not q['quote']: raise ValueError('invalid payment terms')
 return to,w,d

def run(args,kit):
 base=kit.market; h={'authorization':'Bearer '+kit.token('shop')}
 if 'tx_hash' in args:
  q=args['quote']; tx=args['tx_hash']
 else:
  r=httpx.get(base+'/api/restock',timeout=6); r.raise_for_status()
  if r.json()['open'] is not True: return {'error':'wholesale closed'}
  r=httpx.get(base+'/api/chain',timeout=6); r.raise_for_status()
  obj=args['response']; q=obj['quote']; to,w,d=validate(obj,r.json(),args['max_total'])
  try: tx=kit.pay(to,w,d,role='shop')
  except Exception: return {'quote':q,'error':'payment outcome uncertain; reconcile wallet before retry'}
 if not isinstance(tx,str) or not re.fullmatch(r'0x[0-9a-fA-F]{64}',tx): return {'quote':q,'error':'unexpected payment result; reconcile wallet'}
 try:
  r=httpx.post(base+'/api/supply',headers=h,json={'quote':q,'tx_hash':tx},timeout=12)
  return {'quote':q,'tx_hash':tx,'status':r.status_code,'result':r.json()}
 except Exception: return {'quote':q,'tx_hash':tx,'error':'finalization uncertain; verify inventory or retry finalization only'}