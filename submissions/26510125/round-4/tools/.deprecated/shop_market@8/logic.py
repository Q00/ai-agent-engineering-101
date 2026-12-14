import httpx,time,uuid

def run(args,kit):
 op=args.get('op'); h={'authorization':'Bearer '+kit.token('shop'),'cache-control':'no-cache, no-store','pragma':'no-cache'}
 paths={'catalog':'/api/catalog','search':'/api/catalog','demand':'/api/demand','restock':'/api/restock','prices':'/api/supply-prices','inventory':'/api/inventory','inventory_search':'/api/inventory','inventory_count':'/api/inventory'}
 if op in paths:
  r=httpx.get(kit.market+paths[op],headers=h,params={'_':uuid.uuid4().hex},timeout=20); b=r.json()
  if op=='inventory_count': return {'status':r.status_code,'count':len(b.get('units',[])) if isinstance(b,dict) and isinstance(b.get('units'),list) else None}
  if op in ('search','inventory_search'):
   terms=args.get('terms',[]); items=b.get('units',[]) if op=='inventory_search' and isinstance(b,dict) else b
   if isinstance(items,list): b=[x for x in items if any(t.lower() in (x.get('name','')+' '+x.get('category','')).lower() for t in terms)][:int(args.get('limit',40))]
  return {'status':r.status_code,'body':b,'local_now':int(time.time()),'date_header':r.headers.get('date'),'age':r.headers.get('age')}
 if op=='buy':
  if int(args.get('qty',0))!=1 or not args.get('max_cost'):return {'error':'invalid_buy_limits'}
  inv=httpx.get(kit.market+'/api/inventory',headers=h,params={'_':uuid.uuid4().hex},timeout=20).json()
  if not isinstance(inv.get('units'),list) or len(inv['units'])>=80:return {'error':'inventory_limit'}
  r=httpx.post(kit.market+'/api/supply',json={'sku':args['sku'],'qty':int(args['qty'])},headers=h,timeout=20)
  if r.status_code!=402:return {'status':r.status_code,'body':r.json()}
  q=r.json()
  if inv.get('balance',0)-q.get('total',0)<2000000:return {'error':'reserve','quote':q}
  now=time.time()
  for u in q.get('units',[]):
   if u.get('kind')=='food' and (u.get('grade')=='C' or (u.get('expires_at') and u.get('shelf_hours') and u['expires_at']-now < u['shelf_hours']*3600/3)):return {'error':'poor_food_grade','quote':q}
  mc=args.get('max_cost')
  if not q.get('units') or any(u.get('cost') is None or u['cost']>mc for u in q['units']):return {'error':'too_expensive','quote':q}
  if not isinstance(q.get('total'),(int,float)) or q['total']>mc:return {'error':'total_too_expensive','quote':q}
  p=q['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
  r2=httpx.post(kit.market+'/api/supply',json={'quote':q['quote'],'tx_hash':tx},headers=h,timeout=30)
  return {'quote':q,'status':r2.status_code,'body':r2.json()}
 return {'error':'unknown op'}