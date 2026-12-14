import json,time,math,statistics,datetime,httpx

def stamp(x,default):
 try:
  n=float(x); return n/1000 if n>1e12 else n
 except (TypeError,ValueError):
  try: return datetime.datetime.fromisoformat(str(x).replace('Z','+00:00')).timestamp()
  except: return default

def run(args,kit):
 base=kit.market; h={'authorization':'Bearer '+kit.token('shop')}; now=time.time()
 try:
  try:
   with open('owner_policy.json',encoding='utf-8') as f: policy=json.load(f)
   profit=int(policy.get('minimum_profit',policy.get('min_profit',300)))
  except: profit=300
  r=httpx.get(base+'/api/inventory',headers=h,timeout=15); r.raise_for_status(); units=r.json()['units']
  r=httpx.get(base+'/api/catalog',timeout=20); r.raise_for_status(); catalog=r.json()
  if isinstance(catalog,dict): catalog=catalog.get('items',catalog.get('catalog',[]))
  cat={x['sku']:x for x in catalog}; events=[]; after=0
  while True:
   r=httpx.get(base+'/api/ledger',params={'after':after},timeout=15); r.raise_for_status(); batch=r.json()
   if isinstance(batch,dict): batch=batch.get('events',batch.get('ledger',[]))
   if not batch: break
   events.extend(x for x in batch if x.get('kind')=='settle' and x.get('ts',0)>=now-10800)
   nxt=max(int(x.get('seq',0)) for x in batch)
   if nxt<=after: break
   after=nxt
  out=[]; conflicts=[]
  for u in units:
   sku=u['sku']; grade=str(u['grade']).upper(); cost=int(u['cost']); floor=math.ceil((cost+210+profit)/.99); product=cat.get(sku,{})
   lp=product.get('list_price')
   if not lp: return {'error':'missing catalog price','sku':sku}
   allvals=[int(e['data']['amount']) for e in events if e.get('data',{}).get('sku')==sku and isinstance(e['data'].get('amount'),(int,float)) and e['data']['amount']>0]
   gradevals=[int(e['data']['amount']) for e in events if e.get('data',{}).get('sku')==sku and str(e['data'].get('grade','')).upper()==grade and isinstance(e['data'].get('amount'),(int,float)) and e['data']['amount']>0]
   med=None
   if len(gradevals)>=3: med=statistics.median(gradevals); target=med*.93; n=len(gradevals)
   elif len(allvals)>=3: med=statistics.median(allvals); target=med*{'A':1.05,'B':1.0,'C':.8}.get(grade,1); n=len(allvals)
   else: target=lp*{'A':.72,'B':.68,'C':.55}.get(grade,.68); n=len(allvals)
   target=math.floor(target/10+.5)*10
   age=max(0,(now-stamp(u.get('supplied_at'),now))/3600)
   try: shelf=float(product.get('shelf_hours',999999))
   except: shelf=999999
   expiry=stamp(u.get('expires_at'),float('inf'))
   if grade=='C': target=floor+100
   elif age>=3: target=math.floor(target*(.95**int(age-2))+.5)
   if shelf<=24 and age>=6: target=floor
   if floor>lp: conflicts.append({'unit':u.get('unit'),'floor':floor,'list_price':lp})
   price=max(floor,min(int(lp),int(target)))
   if 0<expiry-now<10800: price=min(price,math.ceil(cost*.7))
   out.append({'unit':u.get('unit'),'sku':sku,'품목':u.get('name',''),'등급':grade,'원가':cost,'하한':floor,'중간값':med,'표본 수':n,'가격':price})
  with open('prices.json','w',encoding='utf-8') as f: json.dump(out,f,ensure_ascii=False,indent=2)
  return {'ok':True,'count':len(out),'prices':[f"{x['sku']} {x['등급']} {x['가격']} (하한 {x['하한']}, n={x['표본 수']})" for x in out],'conflicts':conflicts}
 except Exception as e: return {'error':str(e)}