import httpx

def run(args,kit):
 sku=args['sku']; qty=int(args['qty']); limit=int(args.get('max_total',50000))
 if not 1<=qty<=20 or not 1<=limit<=150000:return {'error':'invalid_limit_or_qty'}
 h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=35) as c:
  r=c.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':qty})
  try:q=r.json()
  except Exception:return {'error':'invalid_quote','status':r.status_code}
  if r.status_code!=402:return {'status':r.status_code,'response':q}
  chain=c.get(kit.market+'/api/chain');chain.raise_for_status(); wei=int(chain.json()['credit_wei']); paywei=int(q['pay']['wei'])
  if paywei>limit*wei:return {'skipped':'total_limit','quote':q,'limit':limit}
  units=q.get('units') or (q.get('quote',{}).get('units') if isinstance(q.get('quote'),dict) else None)
  if args.get('max_unit') is not None or args.get('allowed_grades') is not None or args.get('min_expires_at') is not None:
   if not isinstance(units,list) or len(units)!=qty or any(not isinstance(u,dict) or u.get('sku')!=sku for u in units):return {'skipped':'cannot_verify_units','quote':q}
  if args.get('max_unit') is not None:
   if any('cost' not in u or int(u['cost'])>int(args['max_unit']) for u in units):return {'skipped':'cost_limit','quote':q}
  if args.get('allowed_grades') is not None:
   if any(u.get('grade') not in args['allowed_grades'] for u in units):return {'skipped':'grade_limit','quote':q}
  if args.get('min_expires_at') is not None:
   if any(not u.get('expires_at') or float(u['expires_at'])<float(args['min_expires_at']) for u in units):return {'skipped':'expiry_limit','quote':q}
  try: tx=kit.pay(q['pay']['to'],paywei,q['pay'].get('data','0x'),role='shop')
  except Exception as e:return {'error':'payment_uncertain','detail':str(e),'quote_response':q}
  try:
   r2=c.post(kit.market+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx});return {'status':r2.status_code,'tx_hash':tx,'response':r2.json(),'quote_response':q}
  except Exception as e:return {'error':'confirm_failed','tx_hash':tx,'quote_response':q,'detail':str(e)}
