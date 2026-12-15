import httpx,json,time
L='restock_log.jsonl'
def ld(p):
 try:return [json.loads(x) for x in open(p,encoding='utf-8') if x.strip()]
 except:return []
def run(a,k):
 T0=time.time()
 lim={'balance_floor':2500000,'grain_stock_max':600000,'day_buy_max':400000,'window_buy_max':150000,'trial_max':200000}
 try:lim.update(json.load(open('limits.json',encoding='utf-8')))
 except:pass
 logs=ld(L); sales=ld('sales.jsonl'); missing={x.get('sku') for x in ld('missing.jsonl')}
 stock={}
 for p in ('stock.json','inventory.json'):
  try:
   d=json.load(open(p,encoding='utf-8'));d=d.get('stock',d);stock={str(x):int(v.get('qty',v) if isinstance(v,(dict,int,float)) else 0) for x,v in d.items()};break
  except:pass
 sold={x.get('sku') for x in sales}; done=[x for x in logs if x.get('status')=='done']; now=time.time()
 mock=a.get('mock')
 if mock:w=mock['window'];bal=int(mock['balance']);cw=int(mock.get('credit_wei',1))
 else:
  w=httpx.get(k.market+'/api/restock').json();c=httpx.get(k.market+'/api/chain').json();cw=int(c['credit_wei']);bal=int(httpx.post(c['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[k.address('shop'),'latest']}).json()['result'],16)//cw
 if not mock and now<w.get('opens_at',0)<=now+60:
  time.sleep(w['opens_at']-now+1); w=httpx.get(k.market+'/api/restock').json(); now=time.time()
 if not(w.get('opens_at',0)<=now<=w.get('closes_at',0)):return {'window':w,'bought':[]}
 ws=sum(int(x.get('credits',0)) for x in done if x.get('ts',0)>=w['opens_at']);ds=sum(int(x.get('credits',0)) for x in done if x.get('ts',0)>=now-86400);tg=sum(int(x.get('goods_total',0)) for x in done if x.get('trial'));out=[];last=0
 items=a.get('items') or []
 if not items and not mock:
  inv=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')}).json().get('units',[])
  have={}
  for u in inv:have[u.get('sku')]=have.get(u.get('sku'),0)+1
  for sku,t in (lim.get('targets') or {}).items():
   items+=[{'sku':sku,'qty':1}]*max(0,int(t)-have.get(sku,0))
 skipped=set();need={};order=[];meta={};nq={};tries={};rej={}
 for it in items:
  s_=str(it['sku'])
  if s_ not in need:order.append(s_);need[s_]=0;meta[s_]=it;nq[s_]=1;tries[s_]=0
  need[s_]+=max(1,int(it.get('qty',1)))
 while True:
  live=[x for x in order if need[x]>0 and x not in skipped]
  if not live:break
  s_=live[0];q_=max(1,nq[s_])
  while q_ in rej.get(s_,()):q_+=1
  if q_>3 or q_>need[s_]:skipped.add(s_);continue
  it=dict(meta[s_]);it['qty']=q_;tries[s_]+=1
  if tries[s_]>6:skipped.add(s_);continue
  if time.time()-T0>160:out.append({'sku':str(it.get('sku')),'action':'tool_time_up'});break
  if not mock and time.time()>w.get('closes_at',0)-12:out.append({'sku':str(it.get('sku')),'action':'window_closing'});break
  sku=str(it['sku']);q=int(it.get('qty',1));tr=bool(it.get('trial'));prev=any(x.get('sku')==sku and x.get('trial') for x in done)
  if q<1 or sku in missing or (tr and (sku not in sold or prev)) or stock.get(sku,0)+q>lim['grain_stock_max'] or (tr and tg>=lim['trial_max']):skipped.add(sku);out.append({'sku':sku,'action':'reject_limit'});continue
  if last:time.sleep(max(0,10-(time.time()-last)))
  quote=None
  if mock:quote=mock.get('quote')
  else:
   tr_=[]
   for _ in range(4):
    if time.time()-T0>160:break
    try:r=httpx.post(k.market+'/api/supply',json={'sku':sku,'qty':q},headers={'authorization':'Bearer '+k.token('shop')},timeout=20)
    except Exception as e:tr_.append('exc '+type(e).__name__);last=time.time();time.sleep(3);continue
    last=time.time()
    if r.status_code==402:quote=r.json();break
    tr_.append(str(r.status_code)+' '+r.text[:120])
    if r.status_code==429:
     try:wt=float(r.json().get('wait') or 10)
     except Exception:wt=10
     time.sleep(min(max(wt,1),15));continue
    break
  if not quote:
   if not a.get('dry_run'):
    with open(L,'a',encoding='utf-8') as f:f.write(json.dumps({'status':'no_quote','sku':sku,'trace':tr_,'ts':time.time()},ensure_ascii=False)+'\n')
   skipped.add(sku);out.append({'sku':sku,'action':'no_quote','trace':tr_});continue
  cost=(int(quote['pay']['wei'])+cw-1)//cw;goods=int(quote.get('goods',cost))
  try:mref=json.load(open('market_ref.json',encoding='utf-8')).get('ref',{}).get(sku,{})
  except:mref={}
  bad=[]
  for u in quote.get('units') or []:
   g=u.get('grade');rv=mref.get(g) or mref.get('all');fl=(int(u.get('cost',0))*float((lim.get('margin_sku') or {}).get(sku,lim.get('margin',1.03)))+210)/.99
   if rv and fl>rv:bad.append({'grade':g,'cost':u.get('cost'),'floor':round(fl),'ref':rv})
  if bad:
   if not a.get('dry_run'):
    with open(L,'a',encoding='utf-8') as f:f.write(json.dumps({'status':'skipped','reason':'cost over market','sku':sku,'qty':q,'units':bad,'ts':time.time()},ensure_ascii=False)+'\n')
   rej.setdefault(sku,set()).add(q);nq[sku]=q+1
   out.append({'sku':sku,'action':'skipped_cost_over_market','qty':q,'units':bad});continue
  over=bal-cost<lim['balance_floor'] or ws+cost>lim['window_buy_max'] or ds+cost>lim['day_buy_max'] or (tr and tg+goods>lim['trial_max'])
  if over and cost-goods>1000 and not(bal-goods<lim['balance_floor'] or ws+goods>lim['window_buy_max'] or ds+goods>lim['day_buy_max']):
   rej.setdefault(sku,set()).add(q);nq[sku]=q+1
   if not a.get('dry_run'):
    with open(L,'a',encoding='utf-8') as f:f.write(json.dumps({'status':'skipped','reason':'carries storage','sku':sku,'qty':q,'storage':cost-goods,'ts':time.time()},ensure_ascii=False)+'\n')
   out.append({'sku':sku,'action':'skipped_carries_storage','qty':q});continue
  if over:skipped.add(sku);out.append({'sku':sku,'action':'reject_limit'});continue
  if a.get('dry_run'):need[sku]-=q;nq[sku]=1;out.append({'sku':sku,'action':'would_buy','qty':q,'cost':cost});continue
  with open(L,'a',encoding='utf-8') as f:f.write(json.dumps({'status':'paying','sku':sku,'qty':q,'ts':time.time()},ensure_ascii=False)+'\n')
  tx=k.pay(quote['pay']['to'],int(quote['pay']['wei']),quote['pay'].get('data','0x'),'shop')
  cr=None
  for n in range(5):
   cr=httpx.post(k.market+'/api/supply',json={'quote':quote['quote'],'tx_hash':tx},headers={'authorization':'Bearer '+k.token('shop')})
   if cr.status_code==200 and 'units' in cr.json():break
   if cr.status_code in (404,409):break
   time.sleep(3*(n+1))
  if not cr or cr.status_code!=200 or 'units' not in cr.json():
   with open(L,'a',encoding='utf-8') as f:f.write(json.dumps({'status':'paid','sku':sku,'qty':q,'quote':quote.get('quote'),'tx_hash':tx,'confirm':cr.status_code if cr else None,'body':(cr.text[:200] if cr else ''),'ts':time.time()},ensure_ascii=False)+'\n')
   raise RuntimeError('supply confirmation failed: '+(cr.text[:200] if cr else 'no answer'))
  z={'status':'done','sku':sku,'qty':q,'credits':cost,'goods_total':goods,'trial':tr,'ts':time.time(),'tx_hash':tx}
  with open(L,'a',encoding='utf-8') as f:f.write(json.dumps(z,ensure_ascii=False)+'\n')
  need[sku]-=q;nq[sku]=1
  bal-=cost;ws+=cost;ds+=cost;tg+=goods if tr else 0;out.append({'sku':sku,'action':'bought','qty':q,'cost':cost})
 return {'window':w,'planned':len(items),'bought':out,'balance':bal}