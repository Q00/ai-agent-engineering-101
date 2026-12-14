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
 lim=pol.get('purchase_limits',{});cap=int(num(lim.get('total_qty'),24));per=int(num(lim.get('per_sku_qty'),2));maxcost=num(lim.get('cost_total'),160000);now=time.time()
 fresh=[u for u in inv if now-num(u.get('supplied_at'))<=86400];total=len(fresh);spent=sum(num(u.get('cost')) for u in fresh);own={}
 for u in fresh:own[u.get('sku')]=own.get(u.get('sku'),0)+1
 def listp(x):return num(x.get('list_price',x.get('price')),1e12)
 def med(x):
  vals=x.get('recent_sales',x.get('recent_prices',x.get('sales_prices',[])));vals=[num(v.get('price')) if isinstance(v,dict) else num(v) for v in vals] if isinstance(vals,list) else [];vals=[v for v in vals if v>0]
  return statistics.median(vals) if vals else num(x.get('median_price',x.get('list_price')))
 order=sorted(cm,key=lambda s:(listp(cm[s]),s));explicit=[s for s in args.get('skus',[]) if s in cm];order=list(dict.fromkeys(explicit+order));audit=[];results=[];candidates=[];bought=0;last=0
 if args.get('dry_run'):
  for s in order:
   q=min(2,max(0,per-own.get(s,0)),max(0,cap-total))
   audit.append({'sku':s,'name':cm[s].get('name'),'skip':'dry_run: 견적·결제 미실행','list_price':listp(cm[s]),'qty':q})
  return {'dry_run':True,'fresh_total':total,'spent_total':spent,'candidates':[],'skipped':audit[:60]}
 for s in order:
  x=cm[s];q=min(2,max(0,per-own.get(s,0)),max(0,cap-total))
  if q<=0:audit.append({'sku':s,'name':x.get('name'),'skip':'최근 24시간 총량 또는 SKU 한도 소진','qty':0});continue
  if last and not k.testing:time.sleep(max(0,10-(time.time()-last)))
  try:r=httpx.post(base+'/api/supply',headers=h,json={'sku':s,'qty':q},timeout=30);last=time.time()
  except Exception as e:audit.append({'sku':s,'skip':'견적 요청 오류','detail':str(e)[:120]});continue
  if r.status_code!=402:audit.append({'sku':s,'skip':'견적 실패','status':r.status_code});continue
  quote=r.json();tc=num(quote.get('total'),-1);unit=tc/q if tc>=0 else -1;profit=listp(x)*.99-420-unit
  if unit<0:audit.append({'sku':s,'skip':'견적 총액 누락','qty':q});continue
  if unit>15000:audit.append({'sku':s,'skip':'견적 단가 15,000원 초과','unit_cost':unit,'qty':q});continue
  if profit<1500:audit.append({'sku':s,'skip':'기대 순이익 1,500원 미만','unit_cost':unit,'expected_profit':round(profit,2),'qty':q});continue
  if total+q>cap or spent+bought+tc>maxcost:audit.append({'sku':s,'skip':'최근 24시간 매입 한도 초과','unit_cost':unit,'qty':q});continue
  candidates.append(s);pay=quote.get('pay') or {};to=pay.get('to') or quote.get('to');wei=int(pay.get('wei') if pay.get('wei') is not None else quote.get('wei',0));data=pay.get('data') or quote.get('data','0x')
  if not to:results.append({'sku':s,'skip':'결제 주소 누락'});continue
  try:
   tx=k.pay(to,wei,data,role='shop');done=httpx.post(base+'/api/supply',headers=h,json={'quote':quote.get('quote'),'tx_hash':tx},timeout=30)
   if done.status_code==200:total+=q;own[s]=own.get(s,0)+q;bought+=tc;results.append({'sku':s,'name':x.get('name'),'bought':q,'total':tc,'unit_cost':unit,'expected_profit_each':round(profit,2)})
   else:results.append({'sku':s,'skip':'매입 확정 실패','status':done.status_code})
  except Exception as e:results.append({'sku':s,'skip':'결제/확정 오류','detail':str(e)[:120]})
  if total>=cap or spent+bought>=maxcost:break
 valid=[{'sku':s,'qty':own.get(s,1),'priority':'견적·이익 검증'} for s in candidates if own.get(s,0)>0]
 pol.setdefault('purchase_limits',{'cost_total':160000,'per_sku_qty':2,'total_qty':24,'window_hours':24});pol['updated']=time.strftime('%Y-%m-%d');pol['buy_targets']=valid[:12]
 pol['rules']=[r for r in pol.get('rules',[]) if r.get('topic')!='매입']+[{'topic':'매입','basis':'2026-11-29: 허용 범주 list_price 오름차순, 공급 견적 단가 ≤15000 및 list_price×0.99−420−원가 ≥1500; 최근 24h 24개/160000원, SKU당 2개.'}]
 json.dump(pol,open('agent_policy.json','w',encoding='utf8'),ensure_ascii=False)
 res={'fresh_total':total,'spent_total':spent,'bought_cost':bought,'candidates':candidates,'results':results,'skipped':audit}
 json.dump({'ts':now,'res':res},open('supply_audit.json','w',encoding='utf8'),ensure_ascii=False);return res