import httpx,json,time,re,statistics
ALLOWED={'커피/차','주스/코코아/생수','빵','비스켓/쿠키','케이크/파이','우유/두유','요거트','계란','과자','샌드위치','곡물','김치'}
def n(x,d=0):
 try:return float(x)
 except:return d
def run(args,k):
 base=k.market;h={'authorization':'Bearer '+k.token('shop')}
 def get(p):
  r=httpx.get(base+p,headers=h,timeout=25);r.raise_for_status();return r.json()
 inv=get('/api/inventory').get('units',[]);d=get('/api/catalog');items=d.get('items',d.get('catalog',[])) if isinstance(d,dict) else d
 def ok(x):
  c=x.get('category',[]);c='>'.join(c) if isinstance(c,list) else str(c);nm=str(x.get('name',''))
  return any(a in c for a in ALLOWED) or ('즉석조리식품' in c and '두부' in nm) or ('신선과일' in c and any(w in nm for w in ('사과','감귤')))
 cm={x['sku']:x for x in items if isinstance(x,dict) and x.get('sku') and ok(x)}
 try:pol=json.load(open('agent_policy.json',encoding='utf8'))
 except:pol={}
 try:owners=json.load(open('owner_policy.json',encoding='utf8'))
 except:owners=[]
 owner=next((x.get('instruction','') for x in owners if x.get('topic')=='매입'),'') if isinstance(owners,list) else ''
 m=re.search(r'24시간\s*(?:총\s*)?(\d+)개',owner);cap=int(m.group(1)) if m else 40
 m=re.search(r'([\d,]+)원',owner);maxcost=int(m.group(1).replace(',','')) if m else 300000
 m=re.search(r'SKU당\s*(\d+)개',owner);per=int(m.group(1)) if m else 3
 ex={};cl=re.search(r'단\s+([^.;\n]+)',owner)
 if cl:
  ns=re.findall(r'(\d+)개',cl.group(1));ss=re.findall(r'G[a-zA-Z0-9]+',cl.group(1))
  if ns:
   for s in ss:ex[s]=int(ns[-1])
 pr=re.search(r'우선\s*[:：]?\s*([^;\n]+)',owner);pref=re.findall(r'G[a-zA-Z0-9]+',pr.group(1) if pr else '')
 first=list(dict.fromkeys(s for s in pref if s in cm));now=time.time();fresh=[u for u in inv if now-n(u.get('supplied_at'))<=86400];total=len(fresh);spent=sum(n(u.get('cost')) for u in fresh);own={}
 for u in fresh:own[u.get('sku')]=own.get(u.get('sku'),0)+1
 med={};sold={};ledger_error=None
 try:
  after=0
  try:after=max(0,int(json.load(open('market_status_state.json')).get('seq',0))-8000)
  except:pass
  for _ in range(40):
   z=get('/api/ledger?after='+str(after));ev=z.get('rows',z.get('events',z.get('ledger',[]))) if isinstance(z,dict) else z
   if not ev:break
   for e in ev:
    x=e.get('data',e) if isinstance(e.get('data',e),dict) else {};typ=e.get('kind',e.get('type',x.get('kind',x.get('type'))));s=x.get('sku',e.get('sku'));p=n(x.get('amount',x.get('price',e.get('amount',e.get('price',0)))))
    if typ in ('settle','sale','checkout') and s:
     if p>0:med.setdefault(s,[]).append(p)
     ts=n(e.get('ts',e.get('timestamp',x.get('ts',x.get('timestamp')))))
     if ts and now-ts<=86400:sold[s]=sold.get(s,0)+1
   last=max([int(n(e.get('seq',after))) for e in ev])
   if len(ev)<500 or last<=after:break
   after=last
 except Exception as e:ledger_error=str(e)[:150]
 def mp(s,x):return statistics.median(med[s]) if sold.get(s,0)>=3 and med.get(s) else n(x.get('list_price',x.get('price',x.get('median_price'))))*.7
 explicit=[s for s in args.get('skus',[]) if s in cm and s not in first];extra=sorted((s for s in cm if sold.get(s,0)>=10 and s not in first and s not in explicit),key=lambda s:(-sold[s],s));order=list(dict.fromkeys(first+explicit+extra));audit=[];results=[];bought=0;lasttime=0;dry=bool(args.get('dry_run'));c_rejected=0
 def hasc(v):
  if isinstance(v,dict):return any((str(a).lower() in ('grade','등급') and str(b).upper() in ('C','씨등급')) or hasc(b) for a,b in v.items())
  if isinstance(v,list):return any(hasc(a) for a in v)
  return isinstance(v,str) and bool(re.search(r'(?:등급\s*[:=]?\s*C\b|\bgrade\s*[:=]?\s*C\b)',v,re.I))
 for s in order:
  x=cm[s];lim=ex.get(s,per);remaining=min(lim-own.get(s,0),cap-total)
  if remaining<=0:audit.append({'sku':s,'skip':'한도 소진','limit':lim});continue
  if dry:audit.append({'sku':s,'qty':remaining,'priority':s in first,'sold24':sold.get(s,0),'median_price':mp(s,x),'skip':'dry_run'});continue
  streak=0;got=0
  while got<remaining and total<cap and spent+bought<maxcost and streak<3:
   if lasttime and not k.testing:time.sleep(max(0,10-(time.time()-lasttime)))
   try:r=httpx.post(base+'/api/supply',headers=h,json={'sku':s,'qty':1},timeout=30);lasttime=time.time()
   except Exception as e:audit.append({'sku':s,'skip':'견적 오류','detail':str(e)[:120]});break
   if r.status_code!=402:audit.append({'sku':s,'skip':'견적 실패','status':r.status_code});break
   z=r.json()
   if hasc(z):c_rejected+=1;streak+=1;audit.append({'sku':s,'skip':'C등급 견적 거절','qty':1,'streak':streak});continue
   streak=0;tc=n(z.get('total'),-1);profit=mp(s,x)*.99-420-tc
   if tc<0:audit.append({'sku':s,'skip':'견적 총액 누락'});break
   if profit<400:audit.append({'sku':s,'skip':'기대 순이익 400원 미만','expected_profit':round(profit,2)});break
   if total+1>cap or spent+bought+tc>maxcost:audit.append({'sku':s,'skip':'한도 초과'});break
   pay=z.get('pay') or {};to=pay.get('to') or z.get('to');wei=int(pay.get('wei') if pay.get('wei') is not None else z.get('wei',0));data=pay.get('data') or z.get('data','0x')
   if not to:audit.append({'sku':s,'skip':'결제 주소 누락'});break
   try:
    tx=k.pay(to,wei,data,role='shop');done=httpx.post(base+'/api/supply',headers=h,json={'quote':z.get('quote'),'tx_hash':tx},timeout=30)
    if done.status_code!=200:audit.append({'sku':s,'skip':'매입 확정 실패','status':done.status_code});break
    total+=1;bought+=tc;got+=1;results.append({'sku':s,'name':x.get('name'),'qty':1,'total':tc,'expected_profit_each':round(profit,2)})
   except Exception as e:audit.append({'sku':s,'skip':'결제/확정 오류','detail':str(e)[:120]});break
  if streak>=3:audit.append({'sku':s,'skip':'C등급 연속 3회','c_streak':streak})
  if total>=cap or spent+bought>=maxcost:break
 try:old=json.load(open('supply_audit.json',encoding='utf8'));old=old if isinstance(old,list) else []
 except:old=[]
 json.dump((old+audit)[-500:],open('supply_audit.json','w',encoding='utf8'),ensure_ascii=False)
 pol['updated']=time.strftime('%Y-%m-%d');pol['purchase_limits']={'cost_total':maxcost,'per_sku_qty':per,'total_qty':cap,'window_hours':24};pol['buy_targets']=first[:12];json.dump(pol,open('agent_policy.json','w',encoding='utf8'),ensure_ascii=False)
 return {'ok':True,'dry_run':dry,'fresh_total':total,'fresh_spent':spent+bought,'priority':first,'candidates':audit,'purchases':results,'c_rejected':c_rejected,'ledger_error':ledger_error}
