import httpx,time,uuid
def run(args,kit):
 op=args.get('op'); h={'authorization':'Bearer '+kit.token('shop'),'cache-control':'no-cache'}
 paths={'catalog':'/api/catalog','search':'/api/catalog','demand':'/api/demand','restock':'/api/restock','prices':'/api/supply-prices','inventory':'/api/inventory','inventory_search':'/api/inventory','inventory_count':'/api/inventory'}
 if op in paths:
  r=httpx.get(kit.market+paths[op],headers=h,params={'_':uuid.uuid4().hex},timeout=20); b=r.json()
  if op=='inventory_count': return {'status':r.status_code,'count':len(b.get('units',[]))}
  if op in ('search','inventory_search'):
   a=b.get('units',[]) if op=='inventory_search' and isinstance(b,dict) else b; t=args.get('terms',[])
   b=[x for x in a if any(q.lower() in (x.get('name','')+' '+x.get('category','')).lower() for q in t)][:int(args.get('limit',40))] if isinstance(a,list) else []
  return {'status':r.status_code,'body':b,'local_now':int(time.time())}
 if op=='buy':
  mc=args.get('max_cost'); inv=httpx.get(kit.market+'/api/inventory',headers=h,params={'_':uuid.uuid4().hex},timeout=20).json()
  if len(inv.get('units',[]))>=80:return {'error':'inventory_limit'}
  r=httpx.post(kit.market+'/api/supply',json={'sku':args['sku'],'qty':1},headers=h,timeout=20)
  if r.status_code!=402:return {'status':r.status_code,'body':r.json()}
  q=r.json(); us=q.get('units',[])
  if inv.get('balance',0)-q.get('total',0)<2000000:return {'error':'reserve','quote':q}
  if any(u.get('kind')=='food' and u.get('grade')=='C' for u in us):return {'error':'poor_food_grade','quote':q}
  for u in us:
   lim=mc.get(u.get('grade')) if isinstance(mc,dict) else mc
   if lim is None or u.get('cost') is None or u['cost']>lim:return {'error':'too_expensive','quote':q}
  lim=mc.get(us[0].get('grade')) if isinstance(mc,dict) else mc
  if q.get('total',0)>lim:return {'error':'total_too_expensive','quote':q}
  p=q['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
  z=httpx.post(kit.market+'/api/supply',json={'quote':q['quote'],'tx_hash':tx},headers=h,timeout=30)
  return {'quote':q,'status':z.status_code,'body':z.json()}
 return {'error':'unknown op'}