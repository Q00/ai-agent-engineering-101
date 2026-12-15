import httpx,json,time
L='restock_log.jsonl'
def rows(p):
 try:return [json.loads(x) for x in open(p,encoding='utf-8') if x.strip()]
 except:return []
def run(a,k):
 dry=a.get('dry_run',False); mock=a.get('mock'); now=time.time(); lim={'balance_floor':2500000,'grain_stock_max':600000,'day_buy_max':400000,'window_buy_max':150000,'trial_max':200000}
 try: lim.update(json.load(open('limits.json')))
 except: pass
 logs=rows(L); missing={x.get('sku') for x in rows('missing.jsonl')}; sold=set(a.get('sold',[])); stock=a.get('stock_cost',{}) or {}
 if mock: w=mock['window']; bal=int(mock['balance']); cw=int(mock.get('credit_wei',1))
 else:
  w=httpx.get(k.market+'/api/restock').json(); c=httpx.get(k.market+'/api/chain').json(); cw=int(c['credit_wei']); q=httpx.post(c['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[k.address('shop'),'latest']}).json(); bal=int(q['result'],16)//cw
 if not(w.get('opens_at',0)<=now<=w.get('closes_at',0)): return {'window':w,'bought':[]}
 done=[x for x in logs if x.get('status')=='done']; spent=sum(int(x.get('credits',0)) for x in done if x.get('ts',0)>=w['opens_at']); day=sum(int(x.get('credits',0)) for x in done if x.get('ts',0)>=now-86400); trial=sum(int(x.get('goods_total',0)) for x in done if x.get('trial') and (x.get('sku') in sold or x.get('tx_hash') in sold)); out=[]; last=0
 for it in a.get('items',[]):
  sku=it['sku']; qty=int(it.get('qty',1)); tr=bool(it.get('trial'))
  if sku in missing and not it.get('missing',True): out.append({'sku':sku,'action':'skip_missing'}); continue
  if tr and any(x.get('sku')==sku and x.get('tx_hash') not in sold and sku not in sold for x in done): out.append({'sku':sku,'action':'skip_trial_unsold'}); continue
  if tr and trial>=lim['trial_max'] or int(stock.get(sku,0))+qty>lim['grain_stock_max']: out.append({'sku':sku,'action':'reject_limit'}); continue
  if last: time.sleep(max(0,10-(time.time()-last)))
  quote=mock.get('quote') if mock else None
  if not mock:
   for _ in range(6):
    r=httpx.post(k.market+'/api/supply',json={'sku':sku,'qty':qty},headers={'authorization':'Bearer '+k.token('shop')}); last=time.time()
    if r.status_code==402: quote=r.json(); break
    if r.status_code==429: time.sleep(10); continue
    break
  if not quote: out.append({'sku':sku,'action':'no_quote'}); continue
  cost=(int(quote['pay']['wei'])+cw-1)//cw; goods=int(quote.get('goods',cost-int(quote.get('storage',0) or 0)))
  if bal-cost<lim['balance_floor'] or spent+cost>lim['window_buy_max'] or day+cost>lim['day_buy_max'] or tr and trial+goods>lim['trial_max']: out.append({'sku':sku,'action':'reject_limit'}); continue
  tx='0x'+'0'*64 if dry or mock else k.pay(quote['pay']['to'],int(quote['pay']['wei']),quote['pay'].get('data','0x'),'shop'); ok=dry or mock
  if not(dry or mock):
   z=httpx.post(k.market+'/api/supply',json={'quote':quote.get('quote'),'tx_hash':tx},headers={'authorization':'Bearer '+k.token('shop')}); ok=z.status_code<300
  if ok:
   with open(L,'a',encoding='utf-8') as f:f.write(json.dumps({'status':'done','sku':sku,'qty':qty,'credits':cost,'goods_total':goods,'trial':tr,'tx_hash':tx,'ts':time.time()})+'\n')
  out.append({'sku':sku,'action':'bought' if ok else 'paid_unconfirmed','cost':cost}); bal-=cost if ok else 0; spent+=cost if ok else 0; day+=cost if ok else 0; trial+=goods if ok and tr else 0
 return {'window':w,'bought':out}