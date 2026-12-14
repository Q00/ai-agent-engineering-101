import httpx,time,json,os,re,statistics
ALLOWED={('식품','음료','커피/차'),('식품','음료','주스/코코아/생수'),('식품','빵/제과','빵'),('식품','빵/제과','비스켓/쿠키'),('식품','빵/제과','케이크/파이'),('식품','빵/제과','베이킹 용품/재료'),('식품','계란/유제품','우유/두유'),('식품','계란/유제품','요거트'),('식품','계란/유제품','계란'),('식품','기타 가공식품','과자'),('식품','기타 가공식품','샌드위치')}
def n(x,d=0):
 try:return float(x)
 except:return d
def pathcat(c):
 if isinstance(c,list):return tuple(str(z).strip() for z in c if str(z).strip())
 return tuple(z.strip() for z in re.split(r'[>/|]+',str(c or '')) if z.strip())
def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}; b=kit.market
 def get(p):
  r=httpx.get(b+p,headers=h,timeout=25);r.raise_for_status();return r.json()
 inv=get('/api/inventory').get('units',[]); ca=get('/api/catalog'); items=ca.get('items',ca.get('catalog',[])) if isinstance(ca,dict) else ca
 cm={x['sku']:x for x in items if isinstance(x,dict) and x.get('sku') and pathcat(x.get('category')) in ALLOWED}
 pol=json.load(open('agent_policy.json',encoding='utf8')) if os.path.exists('agent_policy.json') else {}; lim=pol.get('purchase_limits',{})
 cap=int(n(lim.get('total_qty'),18)); per=int(n(lim.get('per_sku_qty'),2)); costcap=n(lim.get('cost_total'),250000); minimum=n(pol.get('minimum_expected_profit'),1500); now=time.time()
 fresh=[u for u in inv if now-n(u.get('supplied_at'))<=86400]; total=len(fresh); spent=sum(n(u.get('cost')) for u in fresh); own={}
 for u in fresh:own[u.get('sku')]=own.get(u.get('sku'),0)+1
 def med(x):
  vals=x.get('recent_sales',x.get('recent_prices',x.get('sales_prices',[])));a=[n(v.get('price')) if isinstance(v,dict) else n(v) for v in vals] if isinstance(vals,list) else [];a=[v for v in a if v>0];return statistics.median(a) if a else n(x.get('median_price',x.get('list_price')))
 def cost(x):return n(x.get('cost_price',x.get('cost')))
 def profit(s):return med(cm[s])*.99-420-cost(cm[s])
 avail=[s for s in cm if own.get(s,0)<per]
 explicit=[s for s in args.get('skus',[]) if s in avail]
 targets=pol.get('buy_targets',[]); target_order=[]
 if isinstance(targets,list):
  target_order=[x.get('sku') for x in sorted(targets,key=lambda x:n(x.get('expected_daily_profit')),reverse=True) if isinstance(x,dict) and x.get('sku') in avail]
 talk=set()
 for fn in ('unmet.json','logs/talk.jsonl'):
  try:
   t=open(fn,encoding='utf8').read()
   for s in avail:
    if s in t or cm[s].get('name','') in t:talk.add(s)
  except:pass
 rest=sorted([s for s in avail if s not in explicit and s not in target_order],key=lambda s:(s in talk,profit(s)>=minimum,profit(s)),reverse=True)
 cand=list(dict.fromkeys(explicit+target_order+rest))[:6]
 details=[{'sku':s,'name':cm[s].get('name'),'category':cm[s].get('category'),'cost':cost(cm[s]),'est_profit':round(profit(s),1),'policy_target':next((x for x in targets if isinstance(x,dict) and x.get('sku')==s),None)} for s in cand]
 if args.get('dry_run'):return {'dry_run':True,'fresh_total':total,'allowed_candidates':cand,'candidate_details':details,'rejected_out_of_scope_explicit':[s for s in args.get('skus',[]) if s not in cm]}
 out=[];bought=0;last=0
 for s in cand:
  target=next((x for x in targets if isinstance(x,dict) and x.get('sku')==s),{})
  q=min(max(1,int(n(target.get('qty'),1))),max(0,per-own.get(s,0)),max(0,cap-total))
  if not q:continue
  if last and not kit.testing:time.sleep(max(0,10-(time.time()-last)))
  r=httpx.post(b+'/api/supply',headers=h,json={'sku':s,'qty':q},timeout=30);last=time.time()
  if r.status_code==429 and not kit.testing:
   time.sleep(min(n(r.json().get('wait',10),10),150));r=httpx.post(b+'/api/supply',headers=h,json={'sku':s,'qty':q},timeout=30);last=time.time()
  if r.status_code!=402:out.append({'sku':s,'skip':'견적 실패','status':r.status_code});continue
  quote=r.json();tc=n(quote.get('total'));p=med(cm[s])*.99-420-tc/q
  if total+q>cap or spent+bought+tc>costcap or p<minimum:out.append({'sku':s,'skip':'한도 또는 예상 순이익 미달','profit':round(p,1)});continue
  pay=quote.get('pay') or {};to=pay.get('to') or quote.get('to');wei=int(pay.get('wei') if pay.get('wei') is not None else quote.get('wei',0));data=pay.get('data') or quote.get('data','0x')
  if not to:out.append({'sku':s,'skip':'결제 주소 누락'});continue
  tx=kit.pay(to,wei,data,role='shop');r2=httpx.post(b+'/api/supply',headers=h,json={'quote':quote.get('quote'),'tx_hash':tx},timeout=30)
  if r2.status_code==200:total+=q;own[s]=own.get(s,0)+q;bought+=tc;out.append({'sku':s,'bought':q,'total':tc})
  else:out.append({'sku':s,'skip':'확정 실패','status':r2.status_code})
 res={'fresh_total':total,'spent_total':spent,'bought_cost':bought,'candidates':cand,'results':out}
 try:json.dump({'ts':now,'res':res},open('supply_audit.json','w',encoding='utf8'),ensure_ascii=False)
 except:pass
 return res