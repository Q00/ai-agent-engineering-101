import httpx,time,json,os,statistics

def num(x,d=0):
 try:return float(x)
 except:return d

def run(args,kit):
 b=kit.market; h={'authorization':'Bearer '+kit.token('shop')}; now=time.time()
 def get(p):
  r=httpx.get(b+p,headers=h,timeout=20); r.raise_for_status(); return r.json()
 def supply(j): return httpx.post(b+'/api/supply',headers=h,json=j,timeout=30)
 try:
  inv=get('/api/inventory').get('units',[])
  ca=get('/api/catalog'); items=ca.get('items',ca.get('catalog',[])) if isinstance(ca,dict) else ca
  cm={x.get('sku'):x for x in items if isinstance(x,dict) and x.get('sku')}
  pol=json.load(open('agent_policy.json',encoding='utf8')) if os.path.exists('agent_policy.json') else {}
  lim=pol.get('purchase_limits',{}); cap=int(num(lim.get('total_qty'),18)); per=int(num(lim.get('per_sku_qty'),2)); costcap=num(lim.get('cost_total'),250000); minimum=num(pol.get('minimum_expected_profit'),1500)
  fresh=[u for u in inv if now-num(u.get('supplied_at'))<=86400]; total=len(fresh); spent=sum(num(u.get('cost')) for u in fresh)
  own_map={}
  for u in fresh:
   s=u.get('sku'); own_map[s]=own_map.get(s,0)+1
  def median_price(x):
   vals=x.get('recent_sales',x.get('recent_prices',x.get('sales_prices',[])))
   if isinstance(vals,list):
    a=[num(v.get('price')) if isinstance(v,dict) else num(v) for v in vals]; a=[v for v in a if v>0]
    if a:return statistics.median(a)
   return num(x.get('median_price',x.get('list_price')))
  def est_profit(s):
   x=cm[s]; return median_price(x)*.99-420-num(x.get('cost_price',x.get('cost')))
  avail=[s for s in cm if own_map.get(s,0)<per]
  explicit=[s for s in args.get('skus',[]) if s in cm and own_map.get(s,0)<per]
  wanted=[]
  for fn in ('unmet.json','logs/talk.jsonl'):
   try:
    txt=open(fn,encoding='utf8').read()
    for s in avail:
     x=cm[s]; nm=x.get('name','')
     if s not in wanted and s not in explicit and (s in txt or (nm and nm in txt)): wanted.append(s)
   except:pass
  wanted.sort(key=est_profit,reverse=True)
  rest=sorted([s for s in avail if s not in explicit and s not in wanted],key=est_profit,reverse=True)
  cand=(explicit+wanted+rest)[:6]
  out=[]; bought=0; last=0
  for sku in cand:
   own=own_map.get(sku,0)
   q=min(2,max(0,per-own),max(0,cap-total))
   if q<=0:
    reason='전체 한도' if total>=cap else '품목 한도'; out.append({'sku':sku,'skip':reason}); continue
   if not kit.testing and last: time.sleep(max(0,10-(time.time()-last)))
   r=supply({'sku':sku,'qty':q}); last=time.time()
   if r.status_code==429:
    wait=num(r.json().get('wait',10),10)
    if not kit.testing: time.sleep(min(wait,150))
    r=supply({'sku':sku,'qty':q}); last=time.time()
   if r.status_code!=402:
    out.append({'sku':sku,'skip':'견적 실패','status':r.status_code}); continue
   quote=r.json(); totalcost=num(quote.get('total')); med=median_price(cm[sku]); profit=med*.99-420-totalcost/q
   reason=None
   if total+q>cap:reason='전체 한도'
   elif spent+bought+totalcost>costcap:reason='원가 한도'
   elif profit<minimum:reason='예상 순이익 미달'
   if reason:out.append({'sku':sku,'skip':reason,'qty':q,'expected_profit':round(profit,1)});continue
   pay=quote.get('pay',{}); tx=kit.pay(pay['to'],int(num(pay.get('wei'))),pay.get('data','0x'),role='shop')
   d=supply({'quote':quote.get('quote'),'tx_hash':tx}); out.append({'sku':sku,'status':d.status_code,'qty':q,'cost':totalcost})
   if not d.is_success:continue
   total+=q; bought+=totalcost; own_map[sku]=own+q
  res={'results':out,'spent':bought,'limits':lim,'candidates':cand,'fresh_total':total};json.dump(res,open('supply_audit.json','w'),ensure_ascii=False);return res
 except Exception as e:return {'error':str(e)}
