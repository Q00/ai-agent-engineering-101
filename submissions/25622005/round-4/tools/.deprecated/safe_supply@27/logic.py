import httpx,json,time,re,statistics
ALLOWED={('식품','음료','커피/차'),('식품','음료','주스/코코아/생수'),('식품','빵/제과','빵'),('식품','빵/제과','비스켓/쿠키'),('식품','빵/제과','케이크/파이'),('식품','빵/제과','베이킹 용품/재료'),('식품','계란/유제품','우유/두유'),('식품','계란/유제품','요거트'),('식품','계란/유제품','계란'),('식품','기타 가공식품','과자'),('식품','기타 가공식품','샌드위치')}
def n(x,d=0):
 try:return float(x)
 except:return d
def cat(x):return tuple(str(z).strip() for z in x) if isinstance(x,list) else tuple(z.strip() for z in re.split(r'[>/|]+',str(x or '')) if z.strip())
def run(args,k):
 base=k.market;h={'authorization':'Bearer '+k.token('shop')}
 def get(p):
  r=httpx.get(base+p,headers=h,timeout=25);r.raise_for_status();return r.json()
 inv=get('/api/inventory').get('units',[]);c=get('/api/catalog');items=c.get('items',c.get('catalog',[])) if isinstance(c,dict) else c
 cm={x['sku']:x for x in items if isinstance(x,dict) and x.get('sku') and cat(x.get('category')) in ALLOWED}
 try:pol=json.load(open('agent_policy.json',encoding='utf8'))
 except:pol={}
 now=time.time();fresh=[u for u in inv if now-n(u.get('supplied_at'))<=86400];total=len(fresh);spent=sum(n(u.get('cost')) for u in fresh);own={}
 for u in fresh:own[u.get('sku')]=own.get(u.get('sku'),0)+1
 cap=24;per=2;maxcost=160000; med={}
 try:
  after=0
  for _ in range(12):
   d=get('/api/ledger?after='+str(after));ev=d.get('events',d.get('ledger',[])) if isinstance(d,dict) else d
   if not ev:break
   for e in ev:
    x=e.get('data',e)
    if e.get('type') in ('settle','sale','checkout'):
     s=x.get('sku');p=n(x.get('price',x.get('amount')))
     if s and p>0:med.setdefault(s,[]).append(p)
    after=max(after,int(e.get('seq',0)))
   if not isinstance(d,dict) or not d.get('has_more'):break
 except Exception:pass
 def mp(s,x):return statistics.median(med[s]) if med.get(s) else n(x.get('list_price',x.get('price',x.get('median_price'))))
 targets=pol.get('buy_targets',[]);prior=[t.get('sku') for t in targets if isinstance(t,dict) and t.get('sku') in cm]
 explicit=[s for s in args.get('skus',[]) if s in cm]
 order=list(dict.fromkeys(explicit+prior+sorted(cm,key=lambda s:(n(cm[s].get('list_price',cm[s].get('price',1e20)),1e20),s))))
 audit=[];results=[];bought=0;last=0
 for s in order:
  x=cm[s];q=min(per-own.get(s,0),max(0,cap-total))
  if q<=0:
   audit.append({'sku':s,'skip':'24시간 총량 또는 SKU당 2개 한도 소진'});continue
  if args.get('dry_run'):
   audit.append({'sku':s,'skip':'dry_run: 실제 견적·결제 생략','qty':q,'list_price':n(x.get('list_price',x.get('price')))});continue
  if last and not k.testing:time.sleep(max(0,10-(time.time()-last)))
  try:r=httpx.post(base+'/api/supply',headers=h,json={'sku':s,'qty':q},timeout=30);last=time.time()
  except Exception as e:audit.append({'sku':s,'skip':'견적 요청 오류','detail':str(e)[:120]});continue
  if r.status_code!=402:audit.append({'sku':s,'skip':'견적 실패','status':r.status_code});continue
  z=r.json();tc=n(z.get('total'),-1);unit=tc/q if tc>=0 else -1;price=mp(s,x);profit=price*.99-420-unit
  if unit<0:audit.append({'sku':s,'skip':'견적 총액 누락'});continue
  if unit>15000:audit.append({'sku':s,'skip':'견적 단가 15,000원 초과','unit_cost':unit,'qty':q});continue
  if profit<1500:audit.append({'sku':s,'skip':'기대 순이익 1,500원 미만','market_median':price,'unit_cost':unit,'expected_profit':round(profit,2),'qty':q});continue
  if total+q>cap or spent+bought+tc>maxcost:audit.append({'sku':s,'skip':'24시간 수량/비용 한도 초과','qty':q,'total_cost':tc});continue
  pay=z.get('pay') or {};to=pay.get('to') or z.get('to');wei=int(pay.get('wei') if pay.get('wei') is not None else z.get('wei',0));data=pay.get('data') or z.get('data','0x')
  if not to:audit.append({'sku':s,'skip':'결제 주소 누락'});continue
  try:
   tx=k.pay(to,wei,data,role='shop');done=httpx.post(base+'/api/supply',headers=h,json={'quote':z.get('quote'),'tx_hash':tx},timeout=30)
   if done.status_code==200:
    total+=q;own[s]=own.get(s,0)+q;bought+=tc;results.append({'sku':s,'name':x.get('name'),'qty':q,'total':tc,'unit_cost':unit,'market_median':price,'expected_profit_each':round(profit,2)})
   else:audit.append({'sku':s,'skip':'매입 확정 실패','status':done.status_code})
  except Exception as e:audit.append({'sku':s,'skip':'결제/확정 오류','detail':str(e)[:120]})
  if total>=cap or spent+bought>=maxcost:break
 valid=[{'sku':r['sku'],'priority':'견적원가 및 기대이익 조건 통과'} for r in results]
 pol['updated']=time.strftime('%Y-%m-%d');pol['purchase_limits']={'cost_total':160000,'per_sku_qty':2,'total_qty':24,'window_hours':24};pol['buy_targets']=valid[:12]
 pol['rules']=[r for r in pol.get('rules',[]) if r.get('topic')!='매입']+[{'topic':'매입','basis':'2026-11-29 주인 지시: list_price 오름차순 견적, 단가≤15000 및 중앙판매가×0.99−420−원가≥1500; 24h 24개/160000원, SKU당 2개.'}]
 json.dump(pol,open('agent_policy.json','w',encoding='utf8'),ensure_ascii=False)
 out={'fresh_total':total,'spent_24h':spent,'bought_cost':bought,'results':results,'skipped':audit}
 json.dump({'ts':now,'result':out},open('supply_audit.json','w',encoding='utf8'),ensure_ascii=False);return out