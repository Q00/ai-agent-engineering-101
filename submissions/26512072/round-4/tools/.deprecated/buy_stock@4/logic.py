import httpx,time

def run(args,kit):
 items=args.get('items') or [args]; out=[]; h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=35) as c:
  for item in items:
   sku=item['sku']; qty=int(item['qty'])
   if not 1<=qty<=20: return {'error':'invalid_qty','results':out}
   for attempt in range(4):
    r=c.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':qty})
    try: q=r.json()
    except Exception: return {'error':'invalid_quote','status':r.status_code,'results':out}
    if r.status_code!=429: break
    time.sleep(min(20,max(1,float(q.get('wait',8))+0.5)))
   if r.status_code!=402:
    out.append({'sku':sku,'status':r.status_code,'response':q})
    if r.status_code!=200: break
    continue
   if item.get('max_unit') is not None:
    units=q.get('units') or (q.get('quote',{}).get('units') if isinstance(q.get('quote'),dict) else None)
    if not units:
     out.append({'sku':sku,'skipped':'cannot_verify_cost','quote':q}); continue
    if any(isinstance(u,dict) and u.get('cost',0)>item['max_unit'] for u in units):
     out.append({'sku':sku,'skipped':'cost_limit','quote':q}); continue
   try: tx=kit.pay(q['pay']['to'],int(q['pay']['wei']),q['pay'].get('data','0x'),role='shop')
   except Exception as e: return {'error':'payment_uncertain','sku':sku,'detail':str(e),'quote_response':q,'results':out}
   try:
    r2=c.post(kit.market+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx}); result=r2.json(); out.append({'sku':sku,'status':r2.status_code,'tx_hash':tx,'response':result})
    if r2.status_code!=200: break
   except Exception as e: return {'error':'confirm_failed','sku':sku,'tx_hash':tx,'quote_response':q,'detail':str(e),'results':out}
 return {'results':out}
