import httpx,time
SKU='Gdd41552f'; PRICE=5500; MAX_TOTAL=PRICE-PRICE//100-210-500; MIN_REMAINING=86400
def run(args,kit):
 if kit.testing:
  return {'stage':'test_safety','max_total':MAX_TOTAL,'purchased':False}
 base=kit.market.rstrip('/'); headers={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=20) as c:
  w=c.get(base+'/api/restock')
  try: window=w.json()
  except Exception: window={}
  if w.status_code!=200:return {'stage':'window','status':w.status_code,'body':window,'purchased':False}
  if not window.get('open'):return {'stage':'window_closed','opens_at':window.get('opens_at'),'closes_at':window.get('closes_at'),'purchased':False}
  r=c.post(base+'/api/supply',headers=headers,json={'sku':SKU,'qty':1})
  try: body=r.json()
  except Exception: body={'text':r.text}
  if r.status_code!=402:return {'stage':'quote','status':r.status_code,'body':body,'purchased':False}
  quote=body.get('quote'); pay=body.get('pay'); units=body.get('units') or body.get('goods') or []
  try: total=int(body.get('total'))
  except (TypeError,ValueError):return {'stage':'quote','body':body,'purchased':False}
  if not quote or not isinstance(pay,dict) or total>MAX_TOTAL:return {'stage':'economic_check','quote_total':total,'max_total':MAX_TOTAL,'purchased':False}
  if not isinstance(units,list) or len(units)!=1:return {'stage':'shelf_life_check','quote_total':total,'error':'단일 견적 단위를 확인할 수 없습니다.','purchased':False}
  expiry=units[0].get('expires_at') if isinstance(units[0],dict) else None
  try:
   if expiry is None or float(expiry)-time.time()<MIN_REMAINING:return {'stage':'shelf_life_check','quote_total':total,'expires_at':expiry,'purchased':False}
  except (TypeError,ValueError):return {'stage':'shelf_life_check','quote_total':total,'expires_at':expiry,'purchased':False}
  tx=kit.pay(pay['to'],pay['wei'],pay['data'],role='shop')
  if isinstance(tx,dict):tx=tx.get('tx_hash') or tx.get('hash')
  if not tx:return {'stage':'payment','quote_total':total,'purchased':False}
  done=c.post(base+'/api/supply',headers=headers,json={'quote':quote,'tx_hash':tx})
  try: final=done.json()
  except Exception:final={'text':done.text}
  return {'stage':'confirmation','status':done.status_code,'quote_total':total,'max_total':MAX_TOTAL,'tx_hash':tx,'body':final,'purchased':done.status_code==200}
