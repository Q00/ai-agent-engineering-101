import httpx,json,os,re,time,statistics
ALLOWED={('식품','음료','커피/차'),('식품','음료','주스/코코아/생수'),('식품','빵/제과','빵'),('식품','빵/제과','비스켓/쿠키'),('식품','빵/제과','케이크/파이'),('식품','빵/제과','베이킹 용품/재료'),('식품','계란/유제품','우유/두유'),('식품','계란/유제품','요거트'),('식품','계란/유제품','계란'),('식품','기타 가공식품','과자'),('식품','기타 가공식품','샌드위치')}
def num(x,d=0):
 try:return float(x)
 except:return d
def cat(x):return tuple(str(z).strip() for z in x) if isinstance(x,list) else tuple(z.strip() for z in re.split(r'[>/|]+',str(x or '')) if z.strip())
def run(args,k):
 h={'authorization':'Bearer '+k.token('shop')}; base=k.market
 def get(p):
  r=httpx.get(base+p,headers=h,timeout=25);r.raise_for_status();return r.json()
 inv=get('/api/inventory').get('units',[]); c=get('/api/catalog'); items=c.get('items',c.get('catalog',[])) if isinstance(c,dict) else c
 cm={x['sku']:x for x in items if isinstance(x,dict) and x.get('sku') and cat(x.get('category')) in ALLOWED}
 try:pol=json.load(open('agent_policy.json',encoding='utf8'))
 except:pol={}
 lim=pol.get('purchase_limits',{}); cap=int(num(lim.get('total_qty'),24)); per=int(num(lim.get('per_sku_qty'),2)); maxcost=num(lim.get('cost_total'),160000); now=time.time()
 fresh=[u for u in inv if now-num(u.get('supplied_at'))<=86400]; total=len(fresh); spent=sum(num(u.get('cost')) for u in fresh); own={}
 for u in fresh:own[u.get('sku')]=own.get(u.get('sku'),0)+1
 def cost(x):
  v=x.get('cost_price',x.get('cost')); return num(v,-1) if v is not None else -1
 def med(x):
  vals=x.get('recent_sales',x.get('recent_prices',x.get('sales_prices',[]))); vals=[num(v.get('price')) if isinstance(v,dict) else num(v) for v in vals] if isinstance(vals,list) else []; vals=[v for v in vals if v>0]; return statistics.median(vals) if vals else num(x.get('median_price',x.get('list_price')))
 targets=pol.get('buy_targets',[]); target_map={x.get('sku'):x for x in targets if isinstance(x,dict) and x.get('sku') in cm}
 explicit=[s for s in args.get('skus',[]) if s in cm]
 rest=sorted(cm,key=lambda s:(0 if cost(cm[s])>0 and cost(cm[s])<=15000 else 1, -(med(cm[s])*.99-420-cost(cm[s])) if cost(cm[s])>0 else 999999))
 order=list(dict.fromkeys(explicit+[s for s in target_map if s in cm]+rest)); audit=[]; cand=[]
 for s in order:
  x=cm[s]; co=cost(x); q=min(max(1,int(num(target_map.get(s,{}).get('qty'),1))),max(0,per-own.get(s,0)),max(0,cap-total))
  reason=('원가 미상 제외' if co<0 else '단가 15,000원 초과' if co>15000 else '수량 0: 최근 24시간 총량 또는 SKU 한도 소진' if q<=0 else '최근 24시간 매입 금액 한도 초과' if spent+co*q>maxcost else None)
  if reason:audit.append({'sku':s,'name':x.get('name'),'skip':reason,'unit_cost':co if co>=0 else None,'qty':q})
  else:cand.append(s)
 if args.get('dry_run'):return {'dry_run':True,'fresh_total':total,'spent_total':spent,'candidates':cand[:6],'skipped':audit}
 bought=0; results=[]; last=0
 for s in cand[:6]:
  q=min(max(1,int(num(target_map.get(s,{}).get('qty'),1))),max(0,per-own.get(s,0)),max(0,cap-total))
  if q<=0:audit.append({'sku':s,'skip':'수량 0: 한도 소진'});continue
  if last and not k.testing:time.sleep(max(0,10-(time.time()-last)))
  r=httpx.post(base+'/api/supply',headers=h,json={'sku':s,'qty':q},timeout=30);last=time.time()
  if r.status_code!=402:results.append({'sku':s,'skip':'견적 실패','status':r.status_code});continue
  quote=r.json();tc=num(quote.get('total'));unit=tc/q
  if unit>15000 or total+q>cap or spent+bought+tc>maxcost:audit.append({'sku':s,'skip':'견적 단가 또는 한도 초과','unit_cost':unit,'qty':q});continue
  pay=quote.get('pay') or {};to=pay.get('to') or quote.get('to');wei=int(pay.get('wei') if pay.get('wei') is not None else quote.get('wei',0));data=pay.get('data') or quote.get('data','0x')
  if not to:results.append({'sku':s,'skip':'결제 주소 누락'});continue
  tx=k.pay(to,wei,data,role='shop');done=httpx.post(base+'/api/supply',headers=h,json={'quote':quote.get('quote'),'tx_hash':tx},timeout=30)
  if done.status_code==200:total+=q;own[s]=own.get(s,0)+q;bought+=tc;results.append({'sku':s,'bought':q,'total':tc})
  else:results.append({'sku':s,'skip':'확정 실패','status':done.status_code})
 res={'fresh_total':total,'spent_total':spent,'bought_cost':bought,'candidates':cand[:6],'results':results,'skipped':audit}
 json.dump({'ts':now,'res':res},open('supply_audit.json','w',encoding='utf8'),ensure_ascii=False);return res