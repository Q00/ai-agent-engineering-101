import httpx,time,math

def run(args,kit):
 try:
  sku=str(args.get('sku','')).strip(); sale=int(args.get('sale_price',0)); profit=int(args.get('min_profit',500)); shelf=float(args.get('min_shelf_hours',24)); grade=args.get('grade')
  if not sku or sale<=0 or profit<0 or shelf<0 or not math.isfinite(shelf): return {'ok':False,'reason':'invalid_args'}
  base=kit.market.rstrip('/'); headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
  catalog=httpx.get(base+'/api/catalog',timeout=8).json(); matches=[x for x in catalog if x.get('sku')==sku]
  if len(matches)!=1 or matches[0].get('kind') not in ('food','goods'): return {'ok':False,'reason':'unknown_kind'}
  kind=matches[0]['kind']; window=httpx.get(base+'/api/restock',timeout=8).json()
  if not window.get('open'): return {'ok':False,'reason':'window_closed','opens_at':window.get('opens_at')}
  r=httpx.post(base+'/api/supply',headers=headers,json={'sku':sku,'qty':1},timeout=8)
  if r.status_code!=402: return {'ok':False,'reason':'quote_failed','status':r.status_code,'body':r.text[:500]}
  q=r.json(); units=q.get('units') or []; total=int(q.get('total',0))
  if len(units)!=1 or total<=0 or units[0].get('sku')!=sku: return {'ok':False,'reason':'unexpected_quote'}
  unit=units[0]
  if grade and str(unit.get('grade','')).upper()!=str(grade).upper(): return {'ok':False,'reason':'grade_mismatch'}
  if unit.get('grade') not in ('A','B','C') or 'expires_at' not in unit: return {'ok':False,'reason':'invalid_unit'}
  exp=unit['expires_at']; remaining=None if exp is None else (float(exp)-time.time())/3600
  if kind=='food' and remaining is None: return {'ok':False,'reason':'missing_food_expiry'}
  if remaining is not None and (not math.isfinite(remaining) or remaining<=0 or remaining<shelf): return {'ok':False,'reason':'shelf_life_too_short'}
  storage=math.ceil(total*0.005*48) if kind=='goods' else 0
  costs={'quote_total':total,'purchase_gas_estimate':500,'settlement_estimate':250+math.ceil(sale/100),'future_storage_48h_estimate':storage}
  net=sale-sum(costs.values())
  if net<profit or net<=0: return {'ok':False,'reason':'not_profitable','net_estimate':net,'costs':costs,'unit':unit}
  pay=q.get('pay') or {}
  if not all(k in pay for k in ('to','wei','data')) or not q.get('quote'): return {'ok':False,'reason':'invalid_payment_quote'}
  try: tx=kit.pay(pay['to'],str(pay['wei']),pay['data'],role='shop')
  except Exception as e: return {'ok':False,'reason':'payment_uncertain_do_not_retry','detail':str(e)[:300],'quote':q['quote'],'unit':unit}
  tx_hash=tx[0] if isinstance(tx,(tuple,list)) else tx
  try:
   confirm=httpx.post(base+'/api/supply',headers=headers,json={'quote':q['quote'],'tx_hash':tx_hash},timeout=10)
   if confirm.status_code>=400: return {'ok':False,'reason':'confirmation_failed_do_not_repay','tx_hash':tx_hash,'quote':q['quote'],'status':confirm.status_code}
   return {'ok':True,'costs_estimated':costs,'net_estimate':net,'unit':unit,'remaining_hours':remaining,'tx_hash':tx_hash,'result':confirm.json()}
  except Exception as e: return {'ok':False,'reason':'confirmation_uncertain_do_not_repay','detail':str(e)[:300],'tx_hash':tx_hash,'quote':q['quote']}
 except Exception as e: return {'ok':False,'reason':'exception','detail':str(e)[:300]}
