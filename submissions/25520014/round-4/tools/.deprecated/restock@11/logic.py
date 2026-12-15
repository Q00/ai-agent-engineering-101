import httpx,json,time
L='restock_log.jsonl'
def rd(p):
 try:return [json.loads(x) for x in open(p,encoding='utf-8') if x.strip()]
 except:return []
def run(a,kit):
 m=a.get('mock');dry=a.get('dry_run',False);lim={'balance_floor':2500000,'grain_stock_max':600000,'day_buy_max':400000,'window_buy_max':150000,'trial_max':200000}
 try:lim.update(json.load(open('limits.json')))
 except:pass
 log=rd(L);now=time.time()
 if m:w=m['window'];bal=int(m['balance']);cw=int(m.get('credit_wei',1))
 else:
  w=httpx.get(kit.market+'/api/restock').json();c=httpx.get(kit.market+'/api/chain').json();cw=int(c['credit_wei']);z=httpx.post(c['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']}).json();bal=int(z['result'],16)//cw
 if not w.get('opens_at',0)<=now<=w.get('closes_at',0):return {'window':w,'bought':[]}
 spent=sum(int(x.get('credits',0)) for x in log if x.get('status')=='done' and x.get('ts',0)>=w.get('opens_at',0));trialspent=sum(int(x.get('goods_total',0)) for x in log if x.get('status')=='done' and x.get('trial'));out=[];last=0
 for it in a.get('items',[]):
  sku=it['sku'];qty=int(it.get('qty',1));trial=bool(it.get('trial'));rec=[x for x in log if x.get('sku')==sku]
  if trial and any(x.get('status')=='done' and x.get('tx_hash') not in set(a.get('sold',[])) for x in rec):out.append({'sku':sku,'action':'skip_trial_unsold'});continue
  if trial and trialspent>=lim['trial_max']:out.append({'sku':sku,'action':'reject_trial_max'});continue
  if time.time()-last<10:time.sleep(10-time.time()+last)
  q=m.get('quote') if m else None
  if not q:
   r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty},headers={'authorization':'Bearer '+kit.token('shop')});last=time.time()
   if r.status_code==429:time.sleep(10);r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty},headers={'authorization':'Bearer '+kit.token('shop')});last=time.time()
   if r.status_code==402:q=r.json()
  if not q:out.append({'sku':sku,'action':'no_quote'});continue
  wei=int(q['pay']['wei']);cost=(wei+cw-1)//cw;goods=int(q.get('goods',cost-int(q.get('storage',0) or 0)))
  if bal-cost<lim['balance_floor'] or spent+cost>lim['window_buy_max'] or (trial and trialspent+goods>lim['trial_max']):out.append({'sku':sku,'action':'reject_limit'});continue
  tx='0x'+'0'*64 if dry or m else kit.pay(q['pay']['to'],wei,q['pay'].get('data','0x'),'shop')
  if not dry and not m:time.sleep(10);ok=httpx.post(kit.market+'/api/supply',json={'quote':q.get('quote'),'tx_hash':tx},headers={'authorization':'Bearer '+kit.token('shop')}).status_code<300
  else:ok=True
  out.append({'sku':sku,'action':'bought' if ok else 'paid_unconfirmed','cost':cost})
  if ok:bal-=cost;spent+=cost;trialspent+=goods
 return {'window':w,'bought':out}