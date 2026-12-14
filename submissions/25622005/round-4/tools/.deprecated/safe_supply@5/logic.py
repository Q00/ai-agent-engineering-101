import httpx,time,statistics,json

def run(args,kit):
 skus=args.get('skus') or ([args['sku']] if args.get('sku') else [])
 if not isinstance(skus,list) or not skus or len(skus)>10 or any(not isinstance(s,str) or not s or len(s)>32 for s in skus): return {'error':'invalid sku'}
 h={'authorization':'Bearer '+kit.token('shop')}; b=kit.market; now=time.time()
 def request(method,path,**kw):
  r=httpx.request(method,b+path,headers=h,**kw)
  if r.status_code==429:
   try: delay=float(r.headers.get('retry-after') or r.json().get('wait',r.json().get('retry_after',1)))
   except: delay=1
   if 0<delay<=20: time.sleep(delay); r=httpx.request(method,b+path,headers=h,**kw)
  return r
 def get(p):
  r=request('GET',p,timeout=20); r.raise_for_status(); return r.json()
 units=get('/api/inventory').get('units',[]); rows=[]; seq=0
 for i in range(100):
  z=get('/api/ledger?after='+str(seq)); batch=z if isinstance(z,list) else z.get('ledger',z.get('entries',z.get('events',[])))
  if not batch: break
  rows.extend(batch); n=max(int(x.get('seq',0)) for x in batch)
  if n<=seq: break
  seq=n
 try:
  with open('supply_audit.json',encoding='utf8') as f: audit=json.load(f)
 except: audit=[]
 out=[]; spent=0
 for sku in skus:
  if len(units)>=40: out.append({'sku':sku,'skip':'재고 40개 한도'}); break
  sales=[x for x in rows if x.get('kind')=='settle' and x.get('ts',0)>=now-10800 and x.get('data',{}).get('sku')==sku and isinstance(x.get('data',{}).get('amount'),(int,float))]
  own=[u for u in units if u.get('sku')==sku]
  ownsales=sum(1 for x in sales if x.get('ts',0)>=now-3600 and x.get('data',{}).get('shop','').rstrip('/')==kit.shop_url.rstrip('/'))
  limit=5 if ownsales>=2 else 3
  if sku in ('G5c96ee78','G0d8316fb','G82c2dc86'): limit=min(limit,2)
  if len(sales)<3 or len(own)>=limit: out.append({'sku':sku,'skip':'시세 표본 부족 또는 SKU 한도'}); continue
  r=request('POST','/api/supply',json={'sku':sku,'qty':1},timeout=20)
  try: q=r.json()
  except: out.append({'sku':sku,'error':'견적 파싱 실패','status':r.status_code}); continue
  if r.status_code!=402: out.append({'sku':sku,'status':r.status_code,'body':q}); continue
  a={'time':time.time(),'sku':sku,'storage':q.get('storage'),'fees':q.get('fees'),'total':q.get('total')}; audit.append(a)
  drawn=q.get('units',[]); total=q.get('total'); grade=drawn[0].get('grade') if isinstance(drawn,list) and len(drawn)==1 else None
  same=[x['data']['amount'] for x in sales if x['data'].get('grade')==grade]; allprices=[x['data']['amount'] for x in sales]; reason=None
  median=statistics.median(same) if len(same)>=3 else statistics.median(allprices)*(1.05 if grade=='A' else 1.0)
  expected=median*.97
  if grade not in ('A','B'): reason='C 또는 확인 불가 등급'
  elif not isinstance(total,(int,float)) or total<=0 or total>30000 or spent+total>100000: reason='금액 한도 또는 확인 불가'
  elif total+expected*.01+210+300>expected: reason='예상 판매가 대비 최소이익 미달'
  else:
   for old in own:
    if old.get('grade')!=grade: continue
    supplied=old.get('supplied_at'); uid=old.get('unit')
    found=[x.get('ts',0) for x in rows if x.get('kind')=='supply' and uid and uid in json.dumps(x.get('data',{}),ensure_ascii=False)]
    if not isinstance(supplied,(int,float)): supplied=max(found) if found else 0
    if supplied<now-7200: reason='동급 재고 2시간 경과 또는 시각 미확인'; break
  p=q.get('pay',{})
  if not reason and (not all(k in p for k in ('to','wei')) or not q.get('quote')): reason='결제 정보 확인 불가'
  if reason: out.append({'sku':sku,'skip':reason,'grade':grade,'audit':a}); continue
  tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop'); spent+=total
  rr=request('POST','/api/supply',json={'quote':q['quote'],'tx_hash':tx},timeout=40)
  try: body=rr.json()
  except: body=rr.text
  out.append({'sku':sku,'status':rr.status_code,'body':body,'audit':a,'grade':grade,'median':median,'tx':tx})
  if not rr.is_success: break
  units.extend(drawn)
 with open('supply_audit.json','w',encoding='utf8') as f: json.dump(audit[-100:],f,ensure_ascii=False)
 return {'results':out,'spent':spent}
