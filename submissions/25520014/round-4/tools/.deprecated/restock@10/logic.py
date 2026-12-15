import httpx,json,time
L='restock_log.jsonl'
def rows(p):
 try:return [json.loads(x) for x in open(p,encoding='utf-8') if x.strip()]
 except:return []
def run(a,kit):
 dry=bool(a.get('dry_run')); m=a.get('mock'); now=time.time(); lim={'balance_floor':2500000,'grain_stock_max':600000,'day_buy_max':400000,'window_buy_max':150000,'trial_max':200000}
 try:lim.update(json.load(open('limits.json',encoding='utf-8')))
 except:pass
 log=rows(L); sold=set(a.get('sold') or []); H={'authorization':'Bearer '+kit.token('shop')}
 if m: w,bal,cw=m['window'],int(m['balance']),int(m.get('credit_wei',1))
 else:
  w=httpx.get(kit.market+'/api/restock',timeout=15).json(); c=httpx.get(kit.market+'/api/chain',timeout=15).json(); cw=int(c['credit_wei']); z=httpx.post(c['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15).json(); bal=int(z['result'],16)//cw
 if not(w.get('opens_at',0)<=now<=w.get('closes_at',0)):return {'window':w,'bought':[],'note':'창 닫힘'}
 items=a.get('items') or [{'sku':'G08f8a849','qty':3}]; spent=sum(int(r.get('credits',0)) for r in log if r.get('status')=='done' and r.get('ts',0)>=w.get('opens_at',0)); sc=a.get('stock_cost',0); stock=sum(sc.values()) if isinstance(sc,dict) else int(sc or 0); trials=sum(int(r.get('goods_total',0)) for r in log if r.get('status')=='done' and r.get('trial')); out=[]; last=0
 def put(x):
  if not dry:
   with open(L,'a',encoding='utf-8') as f:f.write(json.dumps(dict(x,ts=time.time()),ensure_ascii=False)+'\n')
 for it in items:
  sku=it['sku']; qty=int(it.get('qty',1)); trial=bool(it.get('trial')); rec=[r for r in log if r.get('sku')==sku]
  if trial and any(r.get('status')=='done' and sku not in sold for r in rec):out.append({'sku':sku,'action':'skip_trial_unsold'});continue
  if trial and trials>=lim['trial_max']:out.append({'sku':sku,'action':'reject_trial_max'});continue
  if time.time()-last<10: time.sleep(10-(time.time()-last))
  if m:q=m['quote']
  else:
   q=None
   for _ in range(4):
    r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty},headers=H,timeout=30); last=time.time()
    if r.status_code==429:time.sleep(10);continue
    if r.status_code==402:q=r.json()
    break
  if not q:out.append({'sku':sku,'action':'no_quote'});continue
  wei=int(q['pay']['wei']); cost=(wei+cw-1)//cw; goods=int(q.get('goods',cost-int(q.get('storage',0) or 0))); unit=(goods+qty-1)//qty
  if (sku=='G0467ce40' or trial) and unit>10000:out.append({'sku':sku,'action':'reject_unit_cap'});continue
  if bal-cost<lim['balance_floor'] or spent+cost>lim['window_buy_max'] or stock+goods>lim['grain_stock_max'] or (trial and trials+goods>lim['trial_max']):out.append({'sku':sku,'action':'reject_limit'});continue
  b={'sku':sku,'qty':qty,'quote':q.get('quote'),'wei':wei,'credits':cost,'goods_total':goods,'storage':q.get('storage',0),'trial':trial};put(dict(b,status='paying')); tx='0x'+'0'*64 if dry else kit.pay(q['pay']['to'],wei,q['pay'].get('data','0x'),'shop');put(dict(b,status='paid',tx_hash=tx))
  if m or dry:ok=True
  else:
   time.sleep(10); rr=httpx.post(kit.market+'/api/supply',json={'quote':q.get('quote'),'tx_hash':tx},headers=H,timeout=60);ok=rr.status_code<300
  if ok:put(dict(b,status='done',tx_hash=tx));bal-=cost;spent+=cost;stock+=goods;trials+=goods
  out.append({'sku':sku,'action':'bought' if ok else 'paid_unconfirmed','cost':cost})
 return {'window':w,'bought':out}