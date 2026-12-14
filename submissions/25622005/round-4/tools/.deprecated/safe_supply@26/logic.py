import httpx,json,time,re,statistics
ALLOWED={('식품','음료','커피/차'),('식품','음료','주스/코코아/생수'),('식품','빵/제과','빵'),('식품','빵/제과','비스켓/쿠키'),('식품','빵/제과','케이크/파이'),('식품','빵/제과','베이킹 용품/재료'),('식품','계란/유제품','우유/두유'),('식품','계란/유제품','요거트'),('식품','계란/유제품','계란'),('식품','기타 가공식품','과자'),('식품','기타 가공식품','샌드위치')}
def num(x,d=0):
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
 lim=pol.get('purchase_limits',{});cap=40;per=3;maxcost=300000;now=time.time()
 fresh=[u for u in inv if now-num(u.get('supplied_at'))<=86400];total=len(fresh);spent=sum(num(u.get('cost')) for u in fresh);own={}
 for u in fresh:own[u.get('sku')]=own.get(u.get('sku'),0)+1
 medians={}
 try:
  after=0
  for _ in range(8):
   d=get('/api/ledger?after='+str(after));ev=d.get('events',d.get('ledger',[])) if isinstance(d,dict) else d
   if not ev:break
   for e in ev:
    if e.get('type') not in ('settle','sale','checkout'):continue
    x=e.get('data',e);s=x.get('sku');p=num(x.get('price',x.get('amount')))
    if s and p>0:medians.setdefault(s,[]).append(p)
    after=max(after,int(e.get('seq',0)))
   if not isinstance(d,dict) or not d.get('has_more'):break
 except Exception:pass
 def market_price(s,x):return statistics.median(medians[s]) if medians.get(s) else num(x.get('median_price',x.get('list_price',x.get('price'))))
 targets=pol.get('buy_targets',[]);priority=[]
 for t in targets:
  s=t.get('sku') if isinstance(t,dict) else None
  if s in cm and s not in priority:priority.append(s)
 explicit=[s for s in args.get('skus',[]) if s in cm]
 order=list(dict.fromkeys(explicit+priority+sorted(cm,key=lambda s:(-market_price(s,cm[s]),s))))
 audit=[];results=[];candidates=[];bought=0;last=0
 if args.get('dry_run'):
  for s in order:audit.append({'sku':s,'skip':'dry_run: 견적·결제 미실행','median_market_price':market_price(s,cm[s]),'qty':min(3,max(0,per-own.get(s,0)),max(0,cap-total))})
  return {'dry_run':True,'fresh_total':total,'spent_total':spent,'candidates':[],'skipped':audit[:60]}
 for s in order:
  x=cm[s];q=min(3,max(0,per-own.get(s,0)),max(0,cap-total))
  if q<=0:audit.append({'sku':s,'skip':'최근 24시간 총량 또는 SKU 한도 소진','qty':0});continue
  if last and not k.testing:time.sleep(max(0,10-(time.time()-last)))
  try:r=httpx.post(base+'/api/supply',headers=h,json={'sku':s,'qty':q},timeout=30);last=time.time()
  except Exception as e:audit.append({'sku':s,'skip':'견적 요청 오류','detail':str(e)[:120]});continue
  if r.status_code!=402:audit.append({'sku':s,'skip':'견적 실패','status':r.status_code});continue
  quote=r.json();tc=num(quote.get('total'),-1);unit=tc/q if tc>=0 else -1;mp=market_price(s,x);profit=mp*.99-420-unit
  if unit<0:audit.append({'sku':s,'skip':'견적 총액 누락','qty':q});continue
  if unit>15000:audit.append({'sku':s,'skip':'견적 단가 15,000원 초과','unit_cost':unit,'qty':q});continue
  if profit<1500:audit.append({'sku':s,'skip':'최근 원장 중앙가 기준 기대 순이익 1,500원 미만','market_median':mp,'unit_cost':unit,'expected_profit':round(profit,2),'qty':q});continue
  if total+q>cap or spent+bought+tc>maxcost:audit.append({'sku':s,'skip':'최근 24시간 매입 한도 초과','unit_cost':unit,'qty':q});continue
  candidates.append(s);pay=quote.get('pay') or {};to=pay.get('to') or quote.get('to');wei=int(pay.get('wei') if pay.get('wei') is not None else quote.get('wei',0));data=pay.get('data') or quote.get('data','0x')
  if not to:results.append({'sku':s,'skip':'결제 주소 누락'});continue
  try:
   tx=k.pay(to,wei,data,role='shop');done=httpx.post(base+'/api/supply',headers=h,json={'quote':quote.get('quote'),'tx_hash':tx},timeout=30)
   if done.status_code==200:total+=q;own[s]=own.get(s,0)+q;bought+=tc;results.append({'sku':s,'name':x.get('name'),'bought':q,'total':tc,'unit_cost':unit,'market_median':mp,'expected_profit_each':round(profit,2)})
   else:results.append({'sku':s,'skip':'매입 확정 실패','status':done.status_code})
  except Exception as e:results.append({'sku':s,'skip':'결제/확정 오류','detail':str(e)[:120]})
  if total>=cap or spent+bought>=maxcost:break
 valid=[{'sku':s,'qty':own.get(s,1),'priority':'최근 원장 중앙가·견적 검증'} for s in candidates if own.get(s,0)>0]
 pol['purchase_limits']={'cost_total':300000,'per_sku_qty':3,'total_qty':40,'window_hours':24}
 pol['updated']=time.strftime('%Y-%m-%d');pol['buy_targets']=valid[:12]
 pol['rules']=[r for r in pol.get('rules',[]) if r.get('topic')!='매입']+[{'topic':'매입','basis':'2026-11-29 주인 지시: buy_targets 우선 견적, 최근 원장 SKU 중앙 판매가×0.99−420−견적 원가로 기대이익 계산; 24h 40개/300000원, SKU당 3개.'}]
 json.dump(pol,open('agent_policy.json','w',encoding='utf8'),ensure_ascii=False)
 res={'fresh_total':total,'spent_total':spent,'bought_cost':bought,'market_median_skus':len(medians),'candidates':candidates,'results':results,'skipped':audit}
 json.dump({'ts':now,'res':res},open('supply_audit.json','w',encoding='utf8'),ensure_ascii=False);return res