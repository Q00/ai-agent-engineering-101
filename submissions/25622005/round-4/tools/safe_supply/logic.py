import httpx,json,time,re,statistics
ALLOWED={'커피/차','주스/코코아/생수','빵','비스켓/쿠키','케이크/파이','우유/두유','요거트','계란','과자','샌드위치','곡물','김치'}
def n(x,d=0):
 try:return float(x)
 except:return d
def run(args,k):
 start=time.monotonic();base=k.market;h={'authorization':'Bearer '+k.token('shop')}
 def get(p):
  r=httpx.get(base+p,headers=h,timeout=15);r.raise_for_status();return r.json()
 inv=get('/api/inventory').get('units',[]);z=get('/api/catalog');items=z.get('items',z.get('catalog',[])) if isinstance(z,dict) else z
 def allowed(x):
  c=x.get('category',[]);c='>'.join(c) if isinstance(c,list) else str(c);nm=str(x.get('name',''))
  return any(a in c for a in ALLOWED) or ('즉석조리식품' in c and '두부' in nm) or ('신선과일' in c and any(w in nm for w in ('사과','감귤')))
 cm={x['sku']:x for x in items if isinstance(x,dict) and x.get('sku')}
 try:pol=json.load(open('agent_policy.json',encoding='utf8'))
 except:pol={}
 try:owners=json.load(open('owner_policy.json',encoding='utf8'))
 except:owners=[]
 owner=next((x.get('instruction','') for x in owners if x.get('topic')=='매입'),'') if isinstance(owners,list) else ''
 m=re.search(r'24시간\s*(?:총\s*)?(\d+)개',owner);cap=int(m.group(1)) if m else 120
 m=re.search(r'([\d,]+)원',owner);maxcost=int(m.group(1).replace(',','')) if m else 2200000
 prefm=re.search(r'우선\s*[:：]?\s*([^;\n]+)',owner);pref=re.findall(r'G[a-zA-Z0-9]+',prefm.group(1) if prefm else '')
 now=time.time();fresh=[u for u in inv if now-n(u.get('supplied_at'))<=86400];total=len(fresh);spent=sum(n(u.get('cost')) for u in fresh);stock={}
 for u in inv:stock[u.get('sku')]=stock.get(u.get('sku'),0)+1
 own={}
 for u in fresh:own[u.get('sku')]=own.get(u.get('sku'),0)+1
 events=[];after=0;ledger_error=None
 try:
  for _ in range(100):
   q=get('/api/ledger?after='+str(after));ev=q.get('rows',q.get('events',q.get('ledger',[]))) if isinstance(q,dict) else q
   if not ev:break
   for e in ev:
    x=e.get('data',e) if isinstance(e.get('data',e),dict) else {};typ=e.get('kind',e.get('type',x.get('kind',x.get('type'))));ts=e.get('ts',x.get('ts',0));ts=n(ts);ts=ts/1000 if ts>1e12 else ts
    if typ=='settle' and ts>=now-86400:events.append((e,x))
   nxt=max([int(e.get('seq',0)) for e in ev] or [after])
   if nxt<=after:break
   after=nxt
 except Exception as e:ledger_error=str(e)[:120]
 sold={};med={}
 for e,x in events:
  s=x.get('sku',e.get('sku'));p=n(x.get('amount',x.get('price',0)))
  if s:sold[s]=sold.get(s,0)+int(n(x.get('qty',1),1));
  if s and p>0:med.setdefault(s,[]).append(p)
 hot=sorted(sold,key=lambda s:(-sold[s],s))[:10]
 try:per=int(re.search(r'SKU당\s*(\d+)개',owner).group(1))
 except:per=3
 popular_cap=max(1,int(cap*.30));popular_used=sum(own.get(s,0) for s in hot);popular_room=max(0,popular_cap-popular_used)
 limits={}
 for s in hot:limits[s]=10
 for s in re.findall(r'(G[a-zA-Z0-9]+)\s+(\d+)개',owner):pass
 exc={s:int(q) for s,q in re.findall(r'(G[a-zA-Z0-9]+)\s+(\d+)개',owner)}
 first=list(dict.fromkeys(s for s in pref if s in cm));explicit=[s for s in args.get('skus',[]) if s in cm and s not in first and s not in hot]
 regular=sorted((s for s,x in cm.items() if allowed(x) and sold.get(s,0)>0 and s not in first and s not in hot),key=lambda s:(-sold.get(s,0),s))
 order=list(dict.fromkeys(hot+first+explicit+regular));audit=[];purchases=[];bought=0;last=0;dry=bool(args.get('dry_run'));more=False;c_rejected=0
 def median(s,x):return statistics.median(med[s]) if med.get(s) else n(x.get('list_price',x.get('price',x.get('median_price'))))*.7
 def cgrade(v):
  if isinstance(v,dict):return any((str(a).lower() in ('grade','등급') and str(b).upper() in ('C','씨등급')) or cgrade(b) for a,b in v.items())
  if isinstance(v,list):return any(cgrade(a) for a in v)
  return isinstance(v,str) and bool(re.search(r'(?:등급\s*[:=]?\s*C\b|\bgrade\s*[:=]?\s*C\b)',v,re.I))
 for ix,s in enumerate(order):
  if time.monotonic()-start>=150:more=True;break
  x=cm[s];is_hot=s in hot;lim=limits.get(s,exc.get(s,per));remain=min(max(0,lim-own.get(s,0)),max(0,cap-total))
  if is_hot:remain=min(remain,popular_room)
  # Short-dated popular products: only replenish approximate one-day demand minus stock.
  exp=x.get('expires_at');days=None
  try:days=(float(exp)/1000 if float(exp)>1e12 else float(exp))-now;days=max(0,days/86400)
  except:pass
  if is_hot and days is not None and days<2:remain=min(remain,max(0,int(sold.get(s,0)*days)-stock.get(s,0)))
  if remain<=0:audit.append({'sku':s,'qty':0,'priority':is_hot,'sold24':sold.get(s,0),'skip':'한도/수요'});continue
  if dry:audit.append({'sku':s,'qty':remain,'priority':is_hot,'sold24':sold.get(s,0),'median_price':median(s,x),'skip':'dry_run'});continue
  got=streak=0
  while got<remain and total<cap and spent+bought<maxcost and streak<3:
   if time.monotonic()-start>=150:more=True;break
   if last and not k.testing:time.sleep(min(10,max(0,10-(time.time()-last))))
   try:r=httpx.post(base+'/api/supply',headers=h,json={'sku':s,'qty':1},timeout=20);last=time.time()
   except Exception as e:audit.append({'sku':s,'skip':'견적 오류','detail':str(e)[:100]});break
   if r.status_code!=402:audit.append({'sku':s,'skip':'견적 실패','status':r.status_code});break
   q=r.json()
   if cgrade(q):c_rejected+=1;streak+=1;audit.append({'sku':s,'skip':'C등급 견적 거절'});continue
   streak=0;tc=n(q.get('total'),-1);profit=median(s,x)*.99-420-tc
   if tc<0 or profit<400:audit.append({'sku':s,'skip':'견적/이익 기준','expected_profit':round(profit,2)});break
   if total+1>cap or spent+bought+tc>maxcost:audit.append({'sku':s,'skip':'한도 초과'});break
   pay=q.get('pay') or {};to=pay.get('to') or q.get('to');wei=int(pay.get('wei') if pay.get('wei') is not None else q.get('wei',0));data=pay.get('data') or q.get('data','0x')
   if not to:audit.append({'sku':s,'skip':'결제 주소 누락'});break
   try:
    tx=k.pay(to,wei,data,role='shop');done=httpx.post(base+'/api/supply',headers=h,json={'quote':q.get('quote'),'tx_hash':tx},timeout=20)
    if done.status_code!=200:audit.append({'sku':s,'skip':'매입 확정 실패','status':done.status_code});break
    total+=1;bought+=tc;got+=1;stock[s]=stock.get(s,0)+1
    if is_hot:popular_room-=1
    purchases.append({'sku':s,'name':x.get('name'),'qty':1,'total':tc,'expected_profit_each':round(profit,2)})
   except Exception as e:audit.append({'sku':s,'skip':'결제/확정 오류','detail':str(e)[:100]});break
  if more:break
  if total>=cap or spent+bought>=maxcost:break
 if dry:more=False
 try:
  old=json.load(open('supply_audit.json',encoding='utf8'));old=old if isinstance(old,list) else []
 except:old=[]
 json.dump((old+audit)[-500:],open('supply_audit.json','w',encoding='utf8'),ensure_ascii=False)
 pol['updated']=time.strftime('%Y-%m-%d');pol['purchase_limits']={'cost_total':maxcost,'per_sku_qty':per,'total_qty':cap,'window_hours':24};pol['buy_targets']=list(dict.fromkeys(hot+first))[:20]
 json.dump(pol,open('agent_policy.json','w',encoding='utf8'),ensure_ascii=False)
 return {'ok':True,'dry_run':dry,'fresh_total':total,'fresh_spent':spent+bought,'popular_top10':[{'sku':s,'sold24':sold[s]} for s in hot],'popular_qty_cap':int(cap*.30),'popular_qty_remaining':popular_room,'candidates':audit,'purchases':purchases,'c_rejected':c_rejected,'ledger_error':ledger_error,'more':more}
