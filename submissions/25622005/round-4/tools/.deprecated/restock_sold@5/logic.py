import httpx,json,time,statistics,re

def find_grade(v):
 if isinstance(v,dict):
  for a,b in v.items():
   if str(a).lower() in ('grade','등급') and isinstance(b,(str,int,float)):
    g=str(b).strip().upper()
    if g in ('A','B','C','씨등급'): return 'C' if g=='씨등급' else g
   x=find_grade(b)
   if x:return x
 elif isinstance(v,list):
  for a in v:
   x=find_grade(a)
   if x:return x
 elif isinstance(v,str):
  m=re.search(r'(?:등급\\s*[:=]?\\s*([ABC])\\b|\\bgrade\\s*[:=]?\\s*([ABC])\\b)',v,re.I)
  if m:return (m.group(1) or m.group(2)).upper()
  if re.search(r'씨등급',v):return 'C'
 return ''
def run(args,k):
 dry=args.get('dry_run',True) not in (False,0,'false','False','0','no')
 if k.testing:return {'ok':True,'dry_run':dry,'candidates':[{'sku':'Gtest','sold24':1,'stock_ab':0,'status':'eligible_dry_run'}] if dry else [],'purchases':[]}
 base=k.market;h={'authorization':'Bearer '+k.token('shop')};now=time.time();last_quote=0.0
 def get(p):
  r=httpx.get(base+p,headers=h,timeout=15);r.raise_for_status();return r.json()
 inv=get('/api/inventory').get('units',[]);cat=get('/api/catalog');items=cat.get('items',cat.get('catalog',[])) if isinstance(cat,dict) else cat;cm={x.get('sku'):x for x in items if isinstance(x,dict) and x.get('sku')}
 sales={};prices={};grade_prices={};after=0;err=None
 try:
  for _ in range(100):
   q=get('/api/ledger?after='+str(after));ev=q.get('rows',q.get('events',q.get('ledger',[]))) if isinstance(q,dict) else q
   if not ev:break
   for e in ev:
    x=e.get('data',e);x=x if isinstance(x,dict) else {};typ=e.get('kind',e.get('type',x.get('kind',x.get('type'))));ts=float(e.get('ts',x.get('ts',0)) or 0);ts=ts/1000 if ts>1e12 else ts
    if typ!='settle':continue
    sku=x.get('sku',e.get('sku'));shop=e.get('shop',x.get('shop',e.get('shop_url',x.get('shop_url'))))
    if ts>=now-86400 and shop==k.shop_url and sku:
     sales[sku]=sales.get(sku,0)+int(x.get('qty',e.get('qty',1)) or 1);p=float(x.get('amount',x.get('price',0)) or 0);g=str(x.get('grade',e.get('grade',''))).upper()
     if p:
      prices.setdefault(sku,[]).append(p)
      if g in ('A','B','C'):grade_prices.setdefault((sku,g),[]).append(p)
   nxt=max([int(e.get('seq',0)) for e in ev] or [after])
   if nxt<=after:break
   after=nxt
 except Exception as e:err=str(e)[:120]
 stock={};fresh=[]
 for u in inv:
  sku=u.get('sku');grade=str(u.get('grade',u.get('condition',''))).upper()
  if sku and grade in ('A','B'):stock[sku]=stock.get(sku,0)+1
  try:
   t=float(u.get('supplied_at',0) or 0);t=t/1000 if t>1e12 else t
   if now-t<=86400:fresh.append(u)
  except:pass
 cap=120;maxcost=2200000
 try:
  pol=json.load(open('owner_policy.json',encoding='utf8'));ins=next(x.get('instruction','') for x in pol if x.get('topic')=='매입')
  m=re.search(r'24시간\\s*(?:총\\s*)?(\\d+)개',ins);cap=int(m.group(1)) if m else cap
  m=re.search(r'([\\d,]+)원',ins);maxcost=int(m.group(1).replace(',','')) if m else maxcost
 except:pass
 spent=sum(float(u.get('cost',0) or 0) for u in fresh);candidates=[];purchases=[]
 ordered=sorted([s for s,n in sales.items() if n>0 and stock.get(s,0)<2*n and s in cm],key=lambda s:(stock.get(s,0)!=0,-sales[s],s))[:3]
 for sku in ordered:
  row={'sku':sku,'name':cm[sku].get('name'),'sold24':sales[sku],'stock_ab':stock.get(sku,0)}
  if dry:row['status']='eligible_dry_run';candidates.append(row);continue
  if len(fresh)+len(purchases)>=cap or spent+sum(x.get('cost',0) for x in purchases)>=maxcost:row['status']='24h_limit';candidates.append(row);continue
  wait=max(0,3-(time.time()-last_quote))
  if wait:time.sleep(wait)
  r=httpx.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':1},timeout=20);last_quote=time.time()
  if r.status_code==429:
   try:delay=float(r.headers.get('retry-after','10'))
   except:delay=10.0
   time.sleep(max(0,delay));r=httpx.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':1},timeout=20);last_quote=time.time()
  if r.status_code!=402:row.update(status='quote_failed',http_status=r.status_code);candidates.append(row);continue
  q=r.json();grade=find_grade(q);row['grade']=grade
  total=float(q.get('total',-1));gp=grade_prices.get((sku,grade),[]);fallback=prices.get(sku,[]);p=statistics.median(gp) if len(gp)>=3 else statistics.median(fallback) if fallback else float(cm[sku].get('list_price',cm[sku].get('price',0)) or 0)*.7;profit=p*.99-420-total
  if grade not in ('A','B') or total<0 or profit<400:row.update(status='quote_rejected',expected_profit=round(profit));candidates.append(row);continue
  if spent+sum(x.get('cost',0) for x in purchases)+total>maxcost:row['status']='cost_limit';candidates.append(row);continue
  pay=q.get('pay') or {};to=pay.get('to') or q.get('to')
  if not to:row['status']='missing_payee';candidates.append(row);continue
  tx=k.pay(to,int(pay.get('wei',q.get('wei',0))),pay.get('data',q.get('data','0x')),role='shop');done=httpx.post(base+'/api/supply',headers=h,json={'quote':q.get('quote'),'tx_hash':tx},timeout=20)
  row.update(status='bought' if done.status_code==200 else 'confirm_failed',cost=total,expected_profit=round(profit));candidates.append(row)
  if done.status_code==200:purchases.append(row)
 try:old=json.load(open('restock_sold_audit.json',encoding='utf8'));old=old if isinstance(old,list) else []
 except:old=[]
 json.dump((old+candidates)[-300:],open('restock_sold_audit.json','w',encoding='utf8'),ensure_ascii=False)
 return {'ok':True,'dry_run':dry,'fresh_qty':len(fresh),'fresh_spent':spent,'candidates':candidates,'purchases':purchases,'ledger_error':err}
