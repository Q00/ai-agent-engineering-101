import httpx,time,json,statistics,math

def run(args,kit):
 skus=args.get('skus') or ([args['sku']] if args.get('sku') else [])
 if not skus:return {'error':'SKU 필요'}
 started=time.time(); out=[]
 for i,sku in enumerate(skus):
  if time.time()-started>=150:return {'results':out,'status':'next_window','remaining':skus[i:]}
  r=one(sku,args,kit,started)
  if r.get('status')=='sleep': return {'results':out,'status':'sleep','sleep_seconds':r['sleep_seconds'],'closes_at':r.get('closes_at'),'skus':skus}
  out.append(r)
 return {'results':out}

def one(sku,args,kit,started):
 now=time.time(); h={'authorization':'Bearer '+kit.token('shop')}; long={'G08f8a849','G0746760c','G3c4127d8','Ge7c7a1f6','G00c60e91','G31c40343'}; cap=8 if sku in long else 2
 try:
  with httpx.Client(timeout=15,headers=h) as c:
   def get(p):
    r=c.get(kit.market+p); r.raise_for_status(); return r.json()
   inv=get('/api/inventory'); surge=get('/api/supply-prices')
   if sku in json.dumps(surge,ensure_ascii=False):return {'sku':sku,'error':'급등 SKU'}
   fresh=[x for x in inv.get('units',[]) if x.get('sku')==sku and x.get('grade') in ('A','B') and (x.get('expires_at') is None or x['expires_at']-now>=86400)]
   if len(fresh)>=cap:return {'sku':sku,'error':'신선 재고 한도','fresh':len(fresh),'cap':cap}
   try:
    cache=json.load(open('shop_front_cache.json',encoding='utf-8'))
   except: cache={}
   if now-cache.get('at',0)<300: entries=cache.get('entries',[])
   else:
    entries=[]; after=-2000
    while True:
     r=c.get(kit.market+'/api/ledger',params={'after':after}); r.raise_for_status(); page=r.json(); entries+=page
     if len(page)<500:break
     after=page[-1]['seq']
    entries=[e for e in entries if e.get('ts',0)>=now-21600]
    json.dump({'at':now,'entries':entries},open('shop_front_cache.json','w',encoding='utf-8'),ensure_ascii=False)
   urls={kit.shop_url.rstrip('/')}
   try: urls.update(x.rstrip('/') for x in json.load(open('our_urls.json',encoding='utf-8')))
   except: pass
   rows=[e for e in entries if e.get('kind')=='settle' and (e.get('data',{}).get('sku') or e.get('data',{}).get('item'))==sku and isinstance(e.get('data',{}).get('amount'),(int,float))]
   own=sum(str(e['data'].get('shop','')).rstrip('/') in urls for e in rows); qty=min(cap-len(fresh),2 if own>=2 else 1)
   if qty<1:return {'sku':sku,'error':'구매 수량 없음'}
   r=c.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty}); q=r.json()
   if r.status_code==429:
    op=q.get('opens_at'); wait=None
    try: wait=max(0,float(op)-time.time()+2)
    except: wait=2
    if wait>150:return {'status':'sleep','sleep_seconds':wait,'closes_at':q.get('closes_at')}
    if not kit.testing: time.sleep(wait)
    r=c.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty}); q=r.json()
   if r.status_code!=402:return {'sku':sku,'status':r.status_code,'body':q}
   if args.get('quote_only'):return {'sku':sku,'status':402,'body':q,'qty':qty}
   if q.get('total',10**20)>min(args.get('max_total',0),args.get('fresh_budget',0)):return {'sku':sku,'error':'지출 한도 초과','quote':q}
   if not rows:return {'sku':sku,'error':'최근 거래 없음','quote':q}
   sample=rows; P=statistics.median(e['data']['amount'] for e in sample); checks=[]
   for u in q.get('units',[]):
    grade=u.get('grade'); hours=(u['expires_at']-now)/3600 if u.get('expires_at') else 99999; floor=math.ceil(u['cost']*1.01+210); T=P-1
    checks.append({'grade':grade,'hours':hours,'floor':floor,'T':T})
    if grade not in ('A','B') or hours<24 or floor>.92*T:return {'sku':sku,'error':'매입 조건 불충족','checks':checks,'quote':q}
   p=q['pay']; tx=kit.pay(p['to'],int(p['wei']),p['data'],role='shop'); s=c.post(kit.market+'/api/supply',json={'quote':q['quote'],'tx_hash':tx}); return {'sku':sku,'status':s.status_code,'body':s.json(),'tx_hash':tx,'checks':checks}
 except Exception as e:return {'sku':sku,'error':str(e)}
