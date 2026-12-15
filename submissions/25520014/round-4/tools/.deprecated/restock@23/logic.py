import httpx,json,time
L='restock_log.jsonl'
def load(p):
 try:
  with open(p,encoding='utf-8') as f:return [json.loads(x) for x in f if x.strip()]
 except:return []
def run(a,k):
 lim={'balance_floor':2500000,'grain_stock_max':600000,'day_buy_max':400000,'window_buy_max':150000,'trial_max':200000}
 try:lim.update(json.load(open('limits.json',encoding='utf-8')))
 except:pass
 logs=load(L); missing={x.get('sku') for x in load('missing.jsonl')}; sales=load('sales.jsonl'); stock={}
 for p in ('stock.json','inventory.json'):
  try:
   d=json.load(open(p,encoding='utf-8'));d=d.get('stock',d);stock={str(x):int(v.get('qty',v) if isinstance(v,(dict,int,float)) else 0) for x,v in d.items()};break
  except:pass
 sold={x.get('sku') for x in sales}; done=[x for x in logs if x.get('status')=='done']; now=time.time()
 if a.get('mock'): w=a['mock']['window'];bal=int(a['mock']['balance']);cw=int(a['mock'].get('credit_wei',1))
 else:
  w=httpx.get(k.market+'/api/restock').json();c=httpx.get(k.market+'/api/chain').json();cw=int(c['credit_wei']);bal=int(httpx.post(c['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[k.address('shop'),'latest']}).json()['result'],16)//cw
 if not(w.get('opens_at',0)<=now<=w.get('closes_at',0)):return {'window':w,'bought':[]}
 ws=sum(int(x.get('credits',0)) for x in done if x.get('ts',0)>=w.get('opens_at',0));ds=sum(int(x.get('credits',0)) for x in done if x.get('ts',0)>=now-86400);tg=sum(int(x.get('goods_total',0)) for x in done if x.get('trial') and x.get('sku') in sold);out=[];last=0
 for it in a.get('items',[]):
  sku=str(it['sku']);q=int(it.get('qty',1));tr=bool(it.get('trial'));prev=any(x.get('sku')==sku and x.get('trial') for x in done)
  if q<1 or sku in missing or (tr and (sku not in sold or prev)) or stock.get(sku,0)+q>lim['grain_stock_max'] or (tr and tg>=lim['trial_max']):out.append({'sku':sku,'action':'reject_limit'});continue
  if last:time.sleep(max(0,10-time.time()+last))
  quote=(a.get('mock') or {}).get('quote');
  for _ in range(6):
   if quote:break
   r=httpx.post(k.market+'/api/supply',json={'sku':sku,'qty':q},headers={'authorization':'Bearer '+k.token('shop')});last=time.time()
   if r.status_code==402:quote=r.json();break
   if r.status_code==429:time.sleep(10);continue
   break
  if not quote:out.append({'sku':sku,'action':'no_quote'});continue
  cost=(int(quote['pay']['wei'])+cw-1)//cw;goods=int(quote.get('goods',cost))
  if bal-cost<lim['balance_floor'] or ws+cost>lim['window_buy_max'] or ds+cost>lim['day_buy_max'] or (tr and tg+goods>lim['trial_max']):out.append({'sku':sku,'action':'reject_limit'});continue
  tx='0x'+'0'*64 if a.get('dry_run') or a.get('mock') else k.pay(quote['pay']['to'],int(quote['pay']['wei']),quote['pay'].get('data','0x'),'shop')
  z={'status':'done','sku':sku,'qty':q,'credits':cost,'goods_total':goods,'trial':tr,'ts':time.time(),'tx_hash':tx}
  if not a.get('dry_run'):
   with open(L,'a',encoding='utf-8') as f:f.write(json.dumps(z,ensure_ascii=False)+'\n')
  bal-=cost;ws+=cost;ds+=cost;tg+=goods if tr else 0;out.append({'sku':sku,'action':'bought','cost':cost})
 return {'window':w,'bought':out}