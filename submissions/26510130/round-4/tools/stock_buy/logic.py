import httpx,time,json,statistics,math
APPLIANCES=['G4e4eabdb','G59e3e5ff','G4426cc8a','G84e88e11']

def run(args,kit):
 skus=list(args.get('skus') or ([args['sku']] if args.get('sku') else []))
 if not skus:return {'error':'SKU 필요'}
 try:
  with httpx.Client(timeout=15,headers={'authorization':'Bearer '+kit.token('shop')}) as c: inv=c.get(kit.market+'/api/inventory').json()
  held={u.get('sku') for u in inv.get('units',[]) if float(u.get('cost',0))>=60000}
  if len(held)<3: skus=[x for x in APPLIANCES if x not in held and x not in skus]+skus
 except Exception: pass
 out=[];start=time.time()
 for i,sku in enumerate(skus):
  if time.time()-start>=150:return {'results':out,'status':'next_window','remaining':skus[i:]}
  out.append(_one(sku,args,kit))
 return {'results':out,'skus':skus}

def _one(sku,args,kit):
 now=time.time();H={'authorization':'Bearer '+kit.token('shop')}
 try:
  with httpx.Client(timeout=15,headers=H) as c:
   inv=c.get(kit.market+'/api/inventory').json();units=[u for u in inv.get('units',[]) if u.get('sku')==sku]
   high=sku in set(APPLIANCES) or any(float(u.get('cost',0))>=60000 for u in units)
   fresh=[u for u in units if u.get('grade') in ('A','B') and (u.get('expires_at') is None or u['expires_at']-now>=86400)]
   cap=3 if high else 8
   if len(fresh)>=cap:return {'sku':sku,'error':'신선 재고 한도','fresh':len(fresh)}
   try:cache=json.load(open('shop_front_cache.json',encoding='utf8'))
   except:cache={}
   rows=cache.get('entries',[]) if now-cache.get('at',0)<300 else []
   if not rows:
    rows=[];after=-2000
    while True:
     z=c.get(kit.market+'/api/ledger',params={'after':after});z.raise_for_status();p=z.json();rows+=p
     if len(p)<500:break
     after=p[-1]['seq']
    rows=[e for e in rows if e.get('ts',0)>=now-21600];json.dump({'at':now,'entries':rows},open('shop_front_cache.json','w',encoding='utf8'),ensure_ascii=False)
   deals=[e for e in rows if e.get('kind')=='settle' and e.get('data',{}).get('sku')==sku]
   qty=1 if high else min(max(1,cap-len(fresh)),2 if len(deals)>=2 else 1)
   r=c.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty});q=r.json()
   if r.status_code==429:
    return {'status':'sleep','sleep_seconds':max(1,float(q.get('opens_at',0))-time.time()+2),'skus':[sku]}
   if r.status_code!=402:return {'sku':sku,'status':r.status_code,'body':q}
   if args.get('quote_only'):return {'sku':sku,'status':402,'body':q}
   P=statistics.median([e['data']['amount'] for e in deals]) if deals else 0;checks=[];ok=bool(deals) or high
   for u in q.get('units',[]):
    hrs=(u['expires_at']-now)/3600 if u.get('expires_at') else 99999;floor=math.ceil(float(u['cost'])*1.01+210);lp=float(u.get('list_price',0));T=(lp*(.85 if u.get('grade')=='A' else .78)-1) if high else P-1
    checks.append({'grade':u.get('grade'),'hours':hrs,'floor':floor,'T':T,'list_price':lp});ok &= u.get('grade') in ('A','B') and hrs>=24 and floor<=.92*T
   if not ok:return {'sku':sku,'error':'매입 조건 불충족','checks':checks,'quote':q}
   if high:
    bal=float(args.get('balance',inv.get('balance',inv.get('wallet_balance',0))) or 0)
    limit=min(1200000,bal*.35)
   else: limit=min(float(args.get('max_total',10**18)),float(args.get('fresh_budget',10**18)))
   if q.get('total',10**30)>limit:return {'sku':sku,'error':'지출 한도 초과','limit':limit,'quote':q}
   p=q['pay'];tx=kit.pay(p['to'],int(p['wei']),p['data'],role='shop');s=c.post(kit.market+'/api/supply',json={'quote':q['quote'],'tx_hash':tx})
   return {'sku':sku,'status':s.status_code,'body':s.json(),'tx_hash':tx,'checks':checks}
 except Exception as e:return {'sku':sku,'error':str(e)}
