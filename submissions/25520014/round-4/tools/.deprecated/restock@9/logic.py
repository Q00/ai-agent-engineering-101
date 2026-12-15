import httpx,json,time
LOG='restock_log.jsonl'
def rd(p):
 try:return [json.loads(x) for x in open(p,encoding='utf-8') if x.strip()]
 except:return []
def run(a,kit):
 dry=bool(a.get('dry_run')); mock=a.get('mock'); now=time.time(); lim={'balance_floor':2500000,'grain_stock_max':600000,'day_buy_max':400000,'window_buy_max':150000,'trial_max':200000}
 try:lim.update(json.load(open('limits.json',encoding='utf-8')))
 except:pass
 log=rd(LOG); missing=rd('missing.jsonl'); sold=set(a.get('sold',[])); H={'authorization':'Bearer '+kit.token('shop')}
 if mock: win,bal,cw=mock['window'],mock['balance'],mock.get('credit_wei',1)
 else:
  win=httpx.get(kit.market+'/api/restock',timeout=15).json(); ch=httpx.get(kit.market+'/api/chain',timeout=15).json(); cw=int(ch['credit_wei']); rp=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15).json(); bal=int(rp['result'],16)//cw
 if not(win.get('opens_at',0)<=now<=win.get('closes_at',0)):return {'window':win,'bought':[],'note':'창 닫힘'}
 items=a.get('items') or [{'sku':'G08f8a849','qty':3}]; spent=sum(r.get('credits',0) for r in log if r.get('status')=='done' and r.get('ts',0)>=win.get('opens_at',0)); stock=int(a.get('stock_cost',0)); trials=sum(r.get('goods_total',0) for r in log if r.get('status')=='done' and r.get('trial')) ; out=[]
 def write(x):
  if not dry:
   with open(LOG,'a',encoding='utf-8') as f:f.write(json.dumps(dict(x,ts=time.time()),ensure_ascii=False)+'\n')
 for it in items:
  sku=it['sku']; qty=int(it.get('qty',1)); trial=bool(it.get('trial')); rec=[r for r in log if r.get('sku')==sku]
  if trial and any(r.get('status')=='done' and sku not in sold for r in rec):out.append({'sku':sku,'action':'skip_trial_unsold'});continue
  if trial and trials>=lim['trial_max']:out.append({'sku':sku,'action':'reject_trial_max'});continue
  q=None
  if mock:q=mock['quote']
  else:
   for attempt in range(3):
    r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty},headers=H,timeout=30)
    if r.status_code==429:time.sleep(10);continue
    if r.status_code==402:q=r.json()
    break
  if not q:out.append({'sku':sku,'action':'no_quote'});continue
  wei=int(q['pay']['wei']); cost=(wei+cw-1)//cw; goods=int(q.get('goods',cost-int(q.get('storage',0) or 0))); unit=(goods+qty-1)//qty
  if unit>10000 and (trial or sku=='G0467ce40'):out.append({'sku':sku,'action':'reject_unit_cap'});continue
  if bal-cost<lim['balance_floor'] or spent+cost>lim['window_buy_max'] or stock+goods>lim['grain_stock_max'] or (trial and trials+goods>lim['trial_max']):out.append({'sku':sku,'action':'reject_limit'});continue
  base={'sku':sku,'qty':qty,'quote':q.get('quote'),'wei':wei,'credits':cost,'goods_total':goods,'storage':q.get('storage',0),'trial':trial};write(dict(base,status='paying')); tx='0x'+'0'*64 if dry else kit.pay(q['pay']['to'],wei,q['pay'].get('data','0x'),'shop');write(dict(base,status='paid',tx_hash=tx))
  if mock or dry:ok=True
  else:
   time.sleep(10); rr=httpx.post(kit.market+'/api/supply',json={'quote':q.get('quote'),'tx_hash':tx},headers=H,timeout=60);ok=rr.status_code<300
  if ok:write(dict(base,status='done',tx_hash=tx));bal-=cost;spent+=cost;stock+=goods;trials+=goods
  out.append({'sku':sku,'action':'bought' if ok else 'paid_unconfirmed','cost':cost})
 return {'window':win,'bought':out}