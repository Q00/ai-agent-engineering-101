import httpx,time,math,statistics,json,collections

def run(args,kit):
 sku=args.get('sku'); now=time.time(); h={'authorization':'Bearer '+kit.token('shop')}
 if not sku:return {'error':'SKU 필요'}
 long={'G08f8a849','G0746760c','G3c4127d8','Ge7c7a1f6','G00c60e91','G31c40343'}
 cap=8 if sku in long else 2
 with httpx.Client(timeout=15,headers=h) as c:
  def get(path):
   r=c.get(kit.market+path); r.raise_for_status(); return r.json()
  inv=get('/api/inventory'); surge=get('/api/supply-prices')
  if sku in json.dumps(surge,ensure_ascii=False): return {'error':'급등 목록 확인 필요 또는 급등 SKU','surge':surge}
  fresh=[x for x in inv.get('units',[]) if x.get('sku')==sku and x.get('grade') in ('A','B') and (x.get('expires_at') is None or x['expires_at']-now>=86400)]
  if len(fresh)>=cap:return {'error':f'신선 재고 {cap}개 이상','cap':cap,'fresh':len(fresh)}
  try:
   with open('shop_front_cache.json',encoding='utf-8') as f: cache=json.load(f)
  except (OSError,ValueError): cache={}
  if now-cache.get('at',0)<300: entries=cache.get('entries',[])
  else:
   entries=[]; after=-2000
   while True:
    r=c.get(kit.market+'/api/ledger',params={'after':after}); r.raise_for_status(); page=r.json(); entries.extend(page)
    if len(page)<500: break
    nxt=page[-1]['seq']
    if nxt==after: raise ValueError('ledger stalled')
    after=nxt
   entries=[e for e in entries if e.get('ts',0)>=now-21600]
   with open('shop_front_cache.json','w',encoding='utf-8') as f: json.dump({'at':now,'entries':entries},f,ensure_ascii=False)
  try:
   with open('our_urls.json',encoding='utf-8') as f: urls={x.rstrip('/') for x in json.load(f)}
  except (OSError,ValueError): return {'error':'가게 URL 기록 없음'}
  urls.add(kit.shop_url.rstrip('/'))
  rows=[e for e in entries if e.get('kind')=='settle' and e.get('ts',0)>=now-21600 and (e.get('data',{}).get('sku') or e.get('data',{}).get('item'))==sku and isinstance(e.get('data',{}).get('amount'),(int,float))]
  own=sum(str(e['data'].get('shop','')).rstrip('/') in urls for e in rows)
  qty=min(cap-len(fresh),2 if own>=2 else 1)
  if qty<1:return {'error':'구매 수량 없음','cap':cap,'fresh':len(fresh)}
  for attempt in range(3):
   r=c.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty}); q=r.json()
   if r.status_code!=429: break
   op=q.get('opens_at')
   if op is None: return {'status':r.status_code,'body':q}
   try: wait=max(0,float(op)-time.time()+3)
   except (TypeError,ValueError): wait=3
   if wait>180:return {'status':429,'body':q,'retry_after':wait}
   time.sleep(wait)
  if r.status_code!=402:return {'status':r.status_code,'body':q}
  if args.get('quote_only'):return {'status':402,'body':q,'qty':qty,'cap':cap}
  if q.get('total',10**20)>min(args.get('max_total',0),args.get('fresh_budget',0)):return {'error':'지출 한도 초과','quote':q}
  if not rows:return {'error':'최근 거래 없음','quote':q}
  sellers=collections.Counter(str(e['data'].get('shop','')).rstrip('/') for e in rows); top=sellers.most_common(1)[0][0]
  L=statistics.median([e['data']['amount'] for e in rows if str(e['data'].get('shop','')).rstrip('/')==top]); checks=[]
  units=q.get('units',[])
  if len(units)!=qty:return {'error':'단품 수 불일치','quote':q}
  for u in units:
   grade=u.get('grade'); same=[e for e in rows if e['data'].get('grade')==grade]; sample=same if len(same)>=3 else rows
   hs=[(e['data']['expires_at']-e['ts'])/3600 for e in sample if isinstance(e['data'].get('expires_at'),(int,float))]
   nonexp=u.get('kind')=='goods' and u.get('expires_at') is None
   if grade not in ('A','B') or not sample or (not hs and not nonexp) or not isinstance(u.get('cost'),(int,float)):return {'error':'등급 또는 기한 통계 부족','quote':q}
   H=statistics.median(hs) if hs else 0; hours=(u['expires_at']-now)/3600 if u.get('expires_at') is not None else float('inf'); P=statistics.median([e['data']['amount'] for e in sample]); T=min(P,L)-1; T*=1-min(.15,max(0,H-hours)*.004); floor=math.ceil(u['cost']*1.01+210); checks.append({'grade':grade,'P':P,'H':H,'L':L,'T':T,'hours':None if nonexp else hours,'floor':floor})
   if hours<max(24,H) or floor>0.92*T:return {'error':'매입 조건 불충족','checks':checks,'quote':q}
  p=q['pay']; tx=kit.pay(p['to'],int(p['wei']),p['data'],role='shop')
  for _ in range(5):
   s=c.post(kit.market+'/api/supply',json={'quote':q['quote'],'tx_hash':tx}); body=s.json()
   if s.status_code!=402 or 'not on chain' not in str(body):break
   time.sleep(3)
  return {'status':s.status_code,'body':body,'tx_hash':tx,'checks':checks,'quote':q,'cap':cap}
