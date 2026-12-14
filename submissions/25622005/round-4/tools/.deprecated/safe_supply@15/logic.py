import httpx,time,json,os

def n(x,d=0):
 try:return float(x)
 except:return d

def run(args,kit):
 b=kit.market; h={'authorization':'Bearer '+kit.token('shop')}; now=time.time()
 def get(p):
  r=httpx.get(b+p,headers=h,timeout=30); r.raise_for_status(); return r.json()
 def post(p,j): return httpx.post(b+p,headers=h,json=j,timeout=40)
 try:
  inv=get('/api/inventory').get('units',[]); z=get('/api/catalog'); items=z.get('items',z.get('catalog',[])) if isinstance(z,dict) else z; cm={x.get('sku'):x for x in items if isinstance(x,dict)}
  pol=json.load(open('agent_policy.json',encoding='utf8')) if os.path.exists('agent_policy.json') else {}; lim=pol.get('purchase_limits',{}); cap=int(n(lim.get('total_qty'))); per=int(n(lim.get('per_sku_qty'))); cc=n(lim.get('cost_total')); minimum=n(pol.get('minimum_expected_profit'),1500)
  fresh=[u for u in inv if now-n(u.get('supplied_at'))<=86400]; total=len(fresh); spent=sum(n(u.get('cost')) for u in fresh); cand=list(args.get('skus',[]))
  for fn in ('unmet.json','logs/talk.jsonl'):
   try:
    lines=open(fn,encoding='utf8').read().splitlines()
    for line in lines:
     t=line
     for sku,x in cm.items():
      if sku not in cand and (sku in t or x.get('name','') in t): cand.append(sku)
   except: pass
  out=[]; bought=0
  for sku in cand:
   if sku not in cm: out.append({'sku':sku,'skip':'카탈로그 없음'}); continue
   own=sum(u.get('sku')==sku and now-n(u.get('supplied_at'))<=86400 for u in inv); q=min(2,max(0,per-own),max(0,cap-total))
   if q<=0: out.append({'sku':sku,'skip':'정책 한도'}); continue
   r=post('/api/supply',{'sku':sku,'qty':q})
   if r.status_code!=402: out.append({'sku':sku,'skip':'견적 실패','status':r.status_code}); continue
   qj=r.json(); cost=n(qj.get('total')); price=n(cm[sku].get('list_price')); reason=None
   if total+q>cap: reason='전체 한도'
   elif spent+bought+cost>cc: reason='원가 한도'
   elif price*.99-420-cost/q<minimum: reason='예상 순이익 미달'
   if reason: out.append({'sku':sku,'skip':reason,'qty':q}); continue
   pay=qj.get('pay',{}); tx=kit.pay(pay['to'],int(n(pay.get('wei'))),pay.get('data','0x'),role='shop'); d=post('/api/supply',{'quote':qj.get('quote'),'tx_hash':tx}); out.append({'sku':sku,'status':d.status_code,'qty':q})
   if not d.is_success: break
   total+=q; bought+=cost
  res={'results':out,'spent':bought,'limits':lim}; json.dump(res,open('supply_audit.json','w'),ensure_ascii=False); return res
 except Exception as e:return {'error':str(e)}
