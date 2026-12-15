import httpx,time,json,statistics,math
APPLIANCES=['G4e4eabdb','G59e3e5ff','G4426cc8a','G84e88e11']
def _checks(units,deals,high,now):
 all_prices=[e['data']['amount'] for e in deals]
 checks=[];passed=[]
 for u in units:
  grade=u.get('grade'); same=[e['data']['amount'] for e in deals if e['data'].get('grade')==grade]
  prices=same if len(same)>=3 else all_prices
  P=statistics.median(prices) if prices else 0
  hrs=(u['expires_at']-now)/3600 if u.get('expires_at') is not None else 99999
  floor=math.ceil(float(u['cost'])*1.01+210);lp=float(u.get('list_price',0))
  T=(lp*(.85 if grade=='A' else .78)-1) if high else P-1
  checks.append({'grade':grade,'hours':hrs,'floor':floor,'T':T,'list_price':lp})
  passed.append((bool(deals) or high) and grade in ('A','B') and hrs>=24 and floor<=.92*T)
 return checks,passed
def run(args,kit):
 skus=list(args.get('skus') or ([args['sku']] if args.get('sku') else []))
 if not skus:return {'error':'SKU 필요'}
 try:
  with open('stock_buy_tried.json',encoding='utf8') as f: tried=json.load(f)
  if not isinstance(tried,dict):tried={}
 except (OSError,ValueError):tried={}
 out=[];skipped=[];start=time.time();spent=0
 for i,sku in enumerate(skus):
  previous=tried.get(sku,{})
  age=time.time()-previous.get('ts',0);outcome=previous.get('outcome')
  if (outcome==200 and age<21600) or (outcome in ('매입 조건 불충족','신선 재고 한도','지출 한도 초과') and age<900):
   skipped.append(sku);continue
  if time.time()-start>=150:return {'results':out,'status':'next_window','remaining':skus[i:],'skipped':skipped}
  a=dict(args);a['_deadline']=start+150
  for k in ('max_total','fresh_budget'):
   if k in a:a[k]=max(0,float(a[k])-spent)
  result=_one(sku,a,kit);out.append(result)
  if result.get('status')=='sleep':return {'results':out,'status':'sleep','sleep_seconds':result['sleep_seconds'],'skus':skus[i:],'skipped':skipped}
  if result.get('status')=='next_window':return {'results':out,'status':'next_window','remaining':skus[i:],'skipped':skipped}
  tried[sku]={'ts':time.time(),'outcome':result.get('error',result.get('status'))}
  with open('stock_buy_tried.json','w',encoding='utf8') as f:json.dump(tried,f,ensure_ascii=False)
  if result.get('status')==200:spent+=float(result.get('paid_total',0))
 return {'results':out,'skus':skus,'skipped':skipped}
def _one(sku,args,kit):
 now=time.time();H={'authorization':'Bearer '+kit.token('shop')};deadline=args.get('_deadline',now+150)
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
   def quote(qty):
    retries=0
    while True:
     if time.time()>=deadline:return None,{'status':'next_window'}
     r=c.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty});q=r.json()
     if r.status_code!=429:return r,q
     delay=float(q.get('sleep_seconds',max(1,float(q.get('opens_at',0))-time.time()+2)))
     if delay<=10 and retries<5 and time.time()+delay+.5<deadline:
      time.sleep(max(0,delay)+.5);retries+=1;continue
     return r,{'status':'sleep','sleep_seconds':max(1,delay),'skus':[sku]}
   r,q=quote(qty)
   if r is None:return {'sku':sku,**q}
   if r.status_code==429:return {'sku':sku,**q}
   if r.status_code!=402:return {'sku':sku,'status':r.status_code,'body':q}
   if args.get('quote_only'):return {'sku':sku,'status':402,'body':q}
   def bad(u):return u.get('grade') not in ('A','B') or (u.get('expires_at') is not None and u['expires_at']-time.time()<86400)
   checks,passed=_checks(q.get('units',[]),deals,high,time.time())
   if qty>1 and (any(bad(u) for u in q.get('units',[])) or (any(passed) and not all(passed))):
    r,q=quote(1)
    if r is None:return {'sku':sku,**q}
    if r.status_code==429:return {'sku':sku,**q}
    if r.status_code!=402:return {'sku':sku,'status':r.status_code,'body':q}
    checks,passed=_checks(q.get('units',[]),deals,high,time.time())
   if not passed or not all(passed):return {'sku':sku,'error':'매입 조건 불충족','checks':checks,'quote':q}
   if high:
    bal=float(args.get('balance',inv.get('balance',inv.get('wallet_balance',0))) or 0);limit=min(1200000,bal*.35)
   else:limit=min(float(args.get('max_total',10**18)),float(args.get('fresh_budget',10**18)))
   if q.get('total',10**30)>limit:return {'sku':sku,'error':'지출 한도 초과','limit':limit,'quote':q}
   p=q['pay'];tx=kit.pay(p['to'],int(p['wei']),p['data'],role='shop');s=c.post(kit.market+'/api/supply',json={'quote':q['quote'],'tx_hash':tx})
   return {'sku':sku,'status':s.status_code,'body':s.json(),'tx_hash':tx,'checks':checks,'paid_total':q.get('total',0)}
 except Exception as e:return {'sku':sku,'error':str(e)}
