import httpx,json,time,re,statistics
ALLOWED={('식품','음료','커피/차'),('식품','음료','주스/코코아/생수'),('식품','빵/제과','빵'),('식품','빵/제과','비스켓/쿠키'),('식품','빵/제과','케이크/파이'),('식품','빵/제과','베이킹 용품/재료'),('식품','계란/유제품','우유/두유'),('식품','계란/유제품','요거트'),('식품','계란/유제품','계란'),('식품','기타 가공식품','과자'),('식품','기타 가공식품','샌드위치'),('식품','시리얼/곡물/콩류','곡물'),('식품','김치/반찬/즉석요리','김치')}
def n(x,d=0):
 try:return float(x)
 except:return d
def cat(x):return tuple(str(z).strip() for z in x) if isinstance(x,list) else tuple(z.strip() for z in str(x or '').split('>') if z.strip())
def run(args,k):
 base=k.market;h={'authorization':'Bearer '+k.token('shop')}
 def get(p):
  r=httpx.get(base+p,headers=h,timeout=25);r.raise_for_status();return r.json()
 inv=get('/api/inventory').get('units',[]);c=get('/api/catalog');items=c.get('items',c.get('catalog',[])) if isinstance(c,dict) else c
 def allowed(x):
  ca=cat(x.get('category'));name=str(x.get('name',''))
  return ca in ALLOWED or (ca==('식품','김치/반찬/즉석요리','즉석조리식품') and '두부' in name) or (ca==('식품','야채/과일','신선과일(부패주의)') and any(w in name for w in ('사과','감귤')))
 cm={x['sku']:x for x in items if isinstance(x,dict) and x.get('sku') and allowed(x)}
 try:pol=json.load(open('agent_policy.json',encoding='utf8'))
 except:pol={}
 try:owners=json.load(open('owner_policy.json',encoding='utf8'))
 except:owners=[]
 owner=next((x.get('instruction','') for x in owners if x.get('topic')=='매입'), '') if isinstance(owners,list) else ''
 m=re.search(r'24시간\s*(?:총\s*)?(\d+)개',owner);cap=int(m.group(1)) if m else 40
 m=re.search(r'([\d,]+)원',owner);maxcost=int(m.group(1).replace(',','')) if m else 300000
 m=re.search(r'SKU당\s*(\d+)개',owner);per=int(m.group(1)) if m else 3
 ex={};clause=re.search(r'단\s+([^;]+)',owner)
 if clause:
  codes=re.findall(r'G[a-zA-Z0-9]+',clause.group(1));nums=re.findall(r'(\d+)개',clause.group(1))
  if nums:
   for sku in codes:ex[sku]=int(nums[-1])
 pr=re.search(r'우선\s*[:：]?\s*([^;\n]+)',owner);ptext=pr.group(1) if pr else '';preferred=re.findall(r'G[a-zA-Z0-9]+',ptext)
 aliases=['계란','G08f8a849','둥굴레차','G3c4127d8','요거트','커피','G02f9f99c','생수','우유','단팥빵']
 # Resolve policy product labels in their written order against catalog; codes retain exact position.
 tokens=re.findall(r'G[a-zA-Z0-9]+|계란|쌀5kg|둥굴레차|쌀2kg|요거트|커피|김치|생수|우유|단팥빵',ptext)
 resolved=[]
 for t in tokens:
  if t.startswith('G'):
   if t in cm:resolved.append(t)
   continue
  kw={'계란':'계란','쌀5kg':'쌀 5kg','둥굴레차':'둥굴레차','쌀2kg':'쌀 2kg','요거트':'요거트','커피':'커피','김치':'김치','생수':'생수','우유':'우유','단팥빵':'단팥빵'}[t]
  matches=[s for s,x in cm.items() if kw.lower() in str(x.get('name','')).lower()]
  if matches:resolved.append(matches[0])
 preferred=list(dict.fromkeys(resolved))
 now=time.time();fresh=[u for u in inv if now-n(u.get('supplied_at'))<=86400];total=len(fresh);spent=sum(n(u.get('cost')) for u in fresh);own={}
 for u in fresh:own[u.get('sku')]=own.get(u.get('sku'),0)+1
 med={};sold24={}
 try:
  after=0
  for _ in range(80):
   d=get('/api/ledger?after='+str(after));ev=d.get('rows',d.get('events',d.get('ledger',[]))) if isinstance(d,dict) else d
   if not ev:break
   for e in ev:
    x=e.get('data',e) if isinstance(e.get('data',e),dict) else {};typ=e.get('kind',e.get('type'));s=x.get('sku',e.get('sku'));p=n(x.get('amount',x.get('price',e.get('amount'))))
    if typ in ('settle','sale','checkout') and s:
     if p>0:med.setdefault(s,[]).append(p)
     ts=n(e.get('ts',e.get('timestamp',x.get('ts'))),0)
     if ts and now-ts<=86400:sold24[s]=sold24.get(s,0)+1
    after=max(after,int(e.get('seq',0)))
   if not isinstance(d,dict) or not d.get('has_more'):break
 except Exception:pass
 def mp(s,x):return statistics.median(med[s]) if med.get(s) else n(x.get('list_price',x.get('price',x.get('median_price'))))
 first=[s for s in preferred if s in cm];explicit=[s for s in args.get('skus',[]) if s in cm and s not in first];eligible=sorted((s for s in cm if sold24.get(s,0)>=10 and s not in first and s not in explicit),key=lambda s:(-sold24[s],s));order=list(dict.fromkeys(first+explicit+eligible))
 audit=[];results=[];bought=0;last=0;dry=bool(args.get('dry_run'))
 for s in order:
  x=cm[s];lim=ex.get(s,per);q=min(lim-own.get(s,0),max(0,cap-total))
  if q<=0:audit.append({'sku':s,'skip':'24시간 총량 또는 SKU당 한도 소진','limit':lim});continue
  if dry:audit.append({'sku':s,'name':x.get('name'),'qty':q,'priority':s in first,'sold24':sold24.get(s,0),'median_price':mp(s,x),'skip':'dry_run: 실제 견적·결제 생략'});continue
  if last and not k.testing:time.sleep(max(0,10-(time.time()-last)))
  try:r=httpx.post(base+'/api/supply',headers=h,json={'sku':s,'qty':q},timeout=30);last=time.time()
  except Exception as e:audit.append({'sku':s,'skip':'견적 요청 오류','detail':str(e)[:120]});continue
  if r.status_code!=402:audit.append({'sku':s,'skip':'견적 실패','status':r.status_code});continue
  z=r.json()
  def hc(v):
   if isinstance(v,dict):return any((str(a).lower() in ('grade','등급') and str(b).upper() in ('C','씨등급')) or hc(b) for a,b in v.items())
   if isinstance(v,list):return any(hc(a) for a in v)
   return isinstance(v,str) and bool(re.search(r'(?:등급\s*[:=]?\s*C\b|\bgrade\s*[:=]?\s*C\b)',v,re.I))
  if hc(z):audit.append({'sku':s,'skip':'C등급 견적 거절'});continue
  tc=n(z.get('total'),-1);unit=tc/q if tc>=0 else -1;profit=mp(s,x)*.99-420-unit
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
 try:old=json.load(open('supply_audit.json',encoding='utf8'));old=old if isinstance(old,list) else []
 except:old=[]
 json.dump((old+audit)[-500:],open('supply_audit.json','w',encoding='utf8'),ensure_ascii=False)
 pol['updated']=time.strftime('%Y-%m-%d');pol['purchase_limits']={'cost_total':maxcost,'per_sku_qty':per,'total_qty':cap,'window_hours':24};pol['buy_targets']=first[:12];json.dump(pol,open('agent_policy.json','w',encoding='utf8'),ensure_ascii=False)
 return {'ok':True,'dry_run':dry,'fresh_total':total,'fresh_spent':spent,'priority':first,'exceptions':ex,'candidates':audit,'purchases':results}