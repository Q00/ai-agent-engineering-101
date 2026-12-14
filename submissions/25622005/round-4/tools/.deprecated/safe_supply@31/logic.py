import httpx,json,time,re,statistics
ALLOWED={('식품','음료','커피/차'),('식품','음료','주스/코코아/생수'),('식품','빵/제과','빵'),('식품','빵/제과','비스켓/쿠키'),('식품','빵/제과','케이크/파이'),('식품','빵/제과','베이킹 용품/재료'),('식품','계란/유제품','우유/두유'),('식품','계란/유제품','요거트'),('식품','계란/유제품','계란'),('식품','기타 가공식품','과자'),('식품','기타 가공식품','샌드위치')}
def n(x,d=0):
 try:return float(x)
 except:return d
def cat(x):return tuple(str(z).strip() for z in x) if isinstance(x,list) else tuple(z.strip() for z in str(x or '').split('>') if z.strip())
def has_c(z):
 def walk(x):
  if isinstance(x,dict):
   for k,v in x.items():
    if str(k).lower() in ('grade','등급') and str(v).strip().upper() in ('C','씨등급'):return True
    if walk(v):return True
  elif isinstance(x,list):return any(walk(v) for v in x)
  elif isinstance(x,str):return bool(re.search(r'(?:등급\s*[:=]?\s*C\b|\bgrade\s*[:=]?\s*C\b)',x,re.I))
  return False
 return walk(z)
def run(args,k):
 base=k.market;h={'authorization':'Bearer '+k.token('shop')}
 def get(p):
  r=httpx.get(base+p,headers=h,timeout=25);r.raise_for_status();return r.json()
 inv=get('/api/inventory').get('units',[]);c=get('/api/catalog');items=c.get('items',c.get('catalog',[])) if isinstance(c,dict) else c
 cm={x['sku']:x for x in items if isinstance(x,dict) and x.get('sku') and cat(x.get('category')) in ALLOWED}
 try:pol=json.load(open('agent_policy.json',encoding='utf8'))
 except:pol={}
 try:owners=json.load(open('owner_policy.json',encoding='utf8'))
 except:owners=[]
 owner=next((x.get('instruction','') for x in owners if x.get('topic')=='매입'), '') if isinstance(owners,list) else ''
 m=re.search(r'24시간\s*총\s*(\d+)개',owner);cap=int(m.group(1)) if m else 40
 m=re.search(r'(\d[\d,]*)원',owner);maxcost=int(m.group(1).replace(',','')) if m else 300000
 m=re.search(r'SKU당\s*(\d+)개',owner);per=int(m.group(1)) if m else 3
 text=re.search(r'우선 SKU.*?:([^;\n]+)',owner);preferred=list(dict.fromkeys(re.findall(r'G[a-zA-Z0-9]+',text.group(1)))) if text else []
 now=time.time();fresh=[u for u in inv if now-n(u.get('supplied_at'))<=86400];total=len(fresh);spent=sum(n(u.get('cost')) for u in fresh);own={}
 for u in fresh:own[u.get('sku')]=own.get(u.get('sku'),0)+1
 med={};sold24={}
 try:
  after=0
  for _ in range(40):
   d=get('/api/ledger?after='+str(after));ev=d.get('events',d.get('ledger',[])) if isinstance(d,dict) else d
   if not ev:break
   for e in ev:
    x=e.get('data',e);typ=e.get('type');s=x.get('sku');p=n(x.get('price',x.get('amount')))
    if typ in ('settle','sale','checkout') and s:
     if p>0:med.setdefault(s,[]).append(p)
     ts=n(e.get('ts',e.get('timestamp',x.get('ts'))),0)
     if ts and now-ts<=86400:sold24[s]=sold24.get(s,0)+1
    after=max(after,int(e.get('seq',0)))
   if not isinstance(d,dict) or not d.get('has_more'):break
 except Exception:pass
 def mp(s,x):return statistics.median(med[s]) if med.get(s) else n(x.get('list_price',x.get('price',x.get('median_price'))))
 first=[s for s in preferred[:8] if s in cm];explicit=[s for s in args.get('skus',[]) if s in cm and s not in first];eligible=sorted((s for s in cm if sold24.get(s,0)>=10 and s not in first and s not in explicit),key=lambda s:(-sold24[s],s));order=list(dict.fromkeys(first+explicit+eligible))
 audit=[];results=[];bought=0;last=0
 for s in order:
  x=cm[s]
  if sold24.get(s,0)>=1:audit.append({'sku':s,'skip':'24시간 내 판매되어 재매입 보류'});continue
  q=min(per-own.get(s,0),max(0,cap-total))
  if q<=0:audit.append({'sku':s,'skip':'24시간 총량 또는 SKU당 한도 소진'});continue
  if args.get('dry_run'):audit.append({'sku':s,'skip':'dry_run: 실제 견적·결제 생략','qty':q});continue
  if last and not k.testing:time.sleep(max(0,10-(time.time()-last)))
  try:r=httpx.post(base+'/api/supply',headers=h,json={'sku':s,'qty':q},timeout=30);last=time.time()
  except Exception as e:audit.append({'sku':s,'skip':'견적 요청 오류','detail':str(e)[:120]});continue
  if r.status_code!=402:audit.append({'sku':s,'skip':'견적 실패','status':r.status_code});continue
  z=r.json()
  if has_c(z):audit.append({'sku':s,'skip':'C등급 견적 거절'});continue
  tc=n(z.get('total'),-1);unit=tc/q if tc>=0 else -1;price=mp(s,x);profit=price*.99-420-unit
  if unit<0:audit.append({'sku':s,'skip':'견적 총액 누락'});continue
  if profit<400:audit.append({'sku':s,'skip':'기대 순이익 400원 미만','expected_profit':round(profit,2)});continue
  if total+q>cap or spent+bought+tc>maxcost:audit.append({'sku':s,'skip':'24시간 수량/비용 한도 초과'});continue
  pay=z.get('pay') or {};to=pay.get('to') or z.get('to');wei=int(pay.get('wei') if pay.get('wei') is not None else z.get('wei',0));data=pay.get('data') or z.get('data','0x')
  if not to:audit.append({'sku':s,'skip':'결제 주소 누락'});continue
  try:
   tx=k.pay(to,wei,data,role='shop');done=httpx.post(base+'/api/supply',headers=h,json={'quote':z.get('quote'),'tx_hash':tx},timeout=30)
   if done.status_code==200:total+=q;bought+=tc;results.append({'sku':s,'name':x.get('name'),'qty':q,'total':tc,'expected_profit_each':round(profit,2)})
   else:audit.append({'sku':s,'skip':'매입 확정 실패','status':done.status_code})
  except Exception as e:audit.append({'sku':s,'skip':'결제/확정 오류','detail':str(e)[:120]})
  if total>=cap or spent+bought>=maxcost:break
 try:
  old=json.load(open('supply_audit.json',encoding='utf8'))
  if not isinstance(old,list):old=[]
 except:old=[]
 all_audit=(old+audit)[-500:];json.dump(all_audit,open('supply_audit.json','w',encoding='utf8'),ensure_ascii=False)
 pol['updated']=time.strftime('%Y-%m-%d');pol['purchase_limits']={'cost_total':maxcost,'per_sku_qty':per,'total_qty':cap,'window_hours':24};pol['buy_targets']=[{'sku':s,'priority':i+1,'basis':'owner_policy 우선 SKU'} for i,s in enumerate(preferred[:8])];pol['rules']=[r for r in pol.get('rules',[]) if r.get('topic')!='매입']+[{'topic':'매입','basis':'owner_policy 우선 SKU, 최근 판매량 및 수익성 기준; 견적 C등급 거절.'}]
 json.dump(pol,open('agent_policy.json','w',encoding='utf8'),ensure_ascii=False)
 return {'ok':True,'bought':results,'audit':audit,'qty_bought':sum(x['qty'] for x in results),'cost_bought':bought,'fresh_total':total}
