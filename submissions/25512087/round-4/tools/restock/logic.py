import httpx,time,json,os
P='restock_journal.json'
def run(args,kit):
 try:
  with open(P) as f: journal=json.load(f)
 except (FileNotFoundError,ValueError): journal=[]
 def save():
  with open(P,'w') as f: json.dump(journal,f,ensure_ascii=False)
 h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}; base=kit.market.rstrip('/'); out=[]; spent=0; start=time.time()
 with httpx.Client(timeout=12) as c:
  if args.get('recover'):
   for e in journal:
    if e.get('state')=='paid' and e.get('tx'):
     try:
      r=c.post(base+'/api/supply',headers=h,json={'quote':e['quote'],'tx_hash':e['tx']}); e['response']=r.json(); e['status']=r.status_code
      if r.is_success: e['state']='confirmed'
      save(); out.append(e)
     except Exception as ex: out.append({'error':str(ex),'tx':e['tx']})
   return {'items':out,'journal':journal}
  items=args.get('items')
  if items is None: items=[{'sku':args.get('sku'),'qty':args.get('qty',1)}]
  if not isinstance(items,list) or len(items)>25: return {'error':'items 최대 25개'}
  budget=max(0,min(int(args.get('budget',1200000)),1200000))
  for it in items:
   if time.time()-start>90: break
   sku=it.get('sku'); qty=int(it.get('qty',1))
   if not sku or not 1<=qty<=10: out.append({'sku':sku,'error':'invalid'}); continue
   try:
    r=c.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':qty}); q=r.json()
    if r.status_code==429: out.append({'sku':sku,'status':429,'response':q}); break
    if r.status_code!=402: out.append({'sku':sku,'status':r.status_code,'response':q}); continue
    total=int(q.get('total',0)); pay=q.get('pay') or {}
    if total<=0 or spent+total>budget: out.append({'sku':sku,'error':'budget','total':total}); continue
    e={'sku':sku,'qty':qty,'total':total,'quote':q.get('quote'),'state':'paying','time':time.time()}; journal.append(e); save()
    tx=kit.pay(pay['to'],int(pay['wei']),pay.get('data','0x'),role='shop'); e.update(state='paid',tx=tx); spent+=total; save()
    r2=c.post(base+'/api/supply',headers=h,json={'quote':e['quote'],'tx_hash':tx}); e.update(status=r2.status_code,response=r2.json())
    if r2.is_success: e['state']='confirmed'
    save(); out.append(e.copy())
    if e['state']!='confirmed': break
   except Exception as ex:
    out.append({'sku':sku,'error':str(ex),'warning':'결제 상태를 장부에서 확인하고 재시도하세요'}); break
 return {'spent':spent,'items':out}
