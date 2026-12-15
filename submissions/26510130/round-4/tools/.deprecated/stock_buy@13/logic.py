import httpx,time,json,statistics,math

def run(args,kit):
 skus=args.get('skus') or ([args['sku']] if args.get('sku') else [])
 if not skus:return {'error':'SKU 필요'}
 out=[]; started=time.time()
 for i,sku in enumerate(skus):
  if time.time()-started>=150:return {'results':out,'status':'next_window','remaining':skus[i:]}
  out.append(one(sku,args,kit))
 return {'results':out}

def one(sku,args,kit):
 now=time.time(); h={'authorization':'Bearer '+kit.token('shop')}
 long={'G08f8a849','G0746760c','G3c4127d8','Ge7c7a1f6','G00c60e91','G31c40343'}
 try:
  with httpx.Client(timeout=15,headers=h) as c:
   def get(p):
    r=c.get(kit.market+p);r.raise_for_status();return r.json()
   inv=get('/api/inventory'); surge=get('/api/supply-prices')
   if sku in json.dumps(surge,ensure_ascii=False):return {'sku':sku,'error':'급등 SKU'}
   units=[u for u in inv.get('units',[]) if u.get('sku')==sku]
   fresh=[u for u in units if u.get('grade') in ('A','B') and (u.get('expires_at') is None or u['expires_at']-now>=86400)]
   high=any(float(u.get('cost',0))>=60000 for u in units);cap=3 if high else (8 if sku in long else 2)
   if len(fresh)>=cap:return {'sku':sku,'error':'신선 재고 한도','fresh':len(fresh),'cap':cap}
   try:cache=json.load(open('shop_front_cache.json',encoding='utf-8'))
   except:cache={}
   entries=cache.get('entries',[]) if now-cache.get('at',0)<300 else []
   if not entries:
    entries=[];after=-2000
    while True:
     r=c.get(kit.market+'/api/ledger',params={'after':after});r.raise_for_status();page=r.json();entries+=page
     if len(page)<500:break
     after=page[-1]['seq']
     if len(entries)>5000:break
    entries=[e for e in entries if e.get('ts',0)>=now-21600];json.dump({'at':now,'entries':entries},open('shop_front_cache.json','w',encoding='utf-8'),ensure_ascii=False)
   rows=[e for e in entries if e.get('kind')=='settle' and (e.get('data',{}).get('sku') or e.get('data',{}).get('item'))==sku and isinstance(e.get('data',{}).get('amount'),(int,float))]
   qty=1 if high else min(cap-len(fresh),2 if len(rows)>=2 else 1)
   if qty<1:return {'sku':sku,'error':'구매 수량 없음'}
   while True:
    r=c.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty});q=r.json()
    if r.status_code!=429:break
    wait=float(q.get('opens_at',0))-time.time()
    if 0<wait<=150: time.sleep(wait+1); continue
    return {'status':'sleep','sleep_seconds':max(1,wait+2),'skus':[sku]}
   if r.status_code!=402:return {'sku':sku,'status':r.status_code,'body':q}
   if args.get('quote_only'):return {'sku':sku,'status':402,'body':q,'qty':qty}
   if not rows and not high:return {'sku':sku,'error':'최근 거래 없음','quote':q}
   P=statistics.median(e['data']['amount'] for e in rows) if rows else 0
   checks=[];ok=True
   for u in q.get('units',[]):
    hours=(u['expires_at']-now)/3600 if u.get('expires_at') else 99999;floor=math.ceil(float(u['cost'])*1.01+210)
    base=float(u.get('list_price',0))
    target=(base*(.85 if u.get('grade')=='A' else .78)-1) if high and not rows else P-1
    checks.append({'grade':u.get('grade'),'hours':hours,'floor':floor,'T':target,'list_price':base})
    ok &= u.get('grade') in ('A','B') and hours>=24 and floor<=.92*target
   if not ok:return {'sku':sku,'error':'매입 조건 불충족','checks':checks,'quote':q}
   limit=min(float(args.get('max_total',10**18)),float(args.get('fresh_budget',10**18)))
   if q.get('total',10**20)>limit:return {'sku':sku,'error':'지출 한도 초과','quote':q}
   p=q['pay'];tx=kit.pay(p['to'],int(p['wei']),p['data'],role='shop');s=c.post(kit.market+'/api/supply',json={'quote':q['quote'],'tx_hash':tx})
   return {'sku':sku,'status':s.status_code,'body':s.json(),'tx_hash':tx,'checks':checks}
 except Exception as e:return {'sku':sku,'error':str(e)}
