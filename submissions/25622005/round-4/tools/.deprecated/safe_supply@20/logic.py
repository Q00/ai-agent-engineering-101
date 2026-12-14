import httpx,time,json,os,re,statistics

def num(x,d=0):
 try:return float(x)
 except:return d

def pack_score(name):
 n=name or ''
 score=0
 for pat,w in [(r'(\d+)\s*(?:개입|입|롤|구|팩|병|봉|개|캔|포|모)',10),(r'(\d+(?:\.\d+)?)\s*kg',50),(r'(\d+(?:\.\d+)?)\s*l(?![a-z])',40),(r'(\d+)\s*g',0.05),(r'(\d+)\s*ml',0.04)]:
  for m in re.finditer(pat,n,re.I):
   score+=num(m.group(1))*w
 if any(k in n for k in ('대용량','박스','업소용','묶음')):
  score+=500
 return round(score,2)

def last_category(cat):
 if isinstance(cat,list):
  parts=[str(x).strip() for x in cat if str(x).strip()]
  return parts[-1] if parts else ''
 s=str(cat or '').strip()
 if not s:return ''
 parts=[p.strip() for p in re.split(r'[>/|]+',s) if p.strip()]
 return parts[-1] if parts else ''

MISS_KW=('찾았는데','없어서','없다','없네','없어','품절','못 샀','못샀','없더라','안 팔','다 나갔','비었')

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
  def unit_cost(x):
   return num(x.get('cost_price',x.get('cost')))
  def est_profit(s):
   x=cm[s]; return median_price(x)*.99-420-unit_cost(x)
  avail=[s for s in cm if own_map.get(s,0)<per]
  explicit=[s for s in args.get('skus',[]) if s in cm and own_map.get(s,0)<per]
  talk_set=set()
  for fn in ('unmet.json','logs/talk.jsonl'):
   try:
    txt=open(fn,encoding='utf8').read()
    for s in avail:
     nm=cm[s].get('name','')
     if s in txt or (nm and nm in txt): talk_set.add(s)
   except:pass
  forum_posts=[]
  try:
   fp=get('/api/forum?role=buyer')
   if isinstance(fp,list): forum_posts=fp[-40:]
   elif isinstance(fp,dict): forum_posts=fp.get('posts',fp.get('items',[]))[-40:]
  except:pass
  forum_hits={}
  for s in avail:
   x=cm[s]
   if unit_cost(x)>30000: continue
   leaf=last_category(x.get('category',''))
   if not leaf: continue
   hits=0
   for p in forum_posts:
    t=p.get('text','') if isinstance(p,dict) else str(p)
    if not t: continue
    if not any(m in t for m in MISS_KW): continue
    if leaf in t:
     hits+=1
   if hits>0: forum_hits[s]=hits
  def sort_key(s):
   prof=est_profit(s); ok=1 if prof>=minimum else 0
   in_talk=1 if s in talk_set else 0
   fh=forum_hits.get(s,0)
   ps=pack_score(cm[s].get('name',''))
   return (ok, in_talk or (1 if fh>0 else 0), in_talk, fh, -ps, prof)
  pool=[s for s in avail if s not in explicit]
  wanted=[s for s in pool if s in talk_set or s in forum_hits]
  wanted.sort(key=sort_key,reverse=True)
  rest=[s for s in pool if s not in wanted]
  rest.sort(key=lambda s:(1 if est_profit(s)>=minimum else 0, est_profit(s), -pack_score(cm[s].get('name',''))),reverse=True)
  cand=(explicit+wanted+rest)[:6]
  details=[{'sku':s,'name':cm[s].get('name',''),'category_leaf':last_category(cm[s].get('category','')),'cost':unit_cost(cm[s]),'est_profit':round(est_profit(s),1),'in_talk':s in talk_set,'forum_hits':forum_hits.get(s,0),'pack_score':pack_score(cm[s].get('name',''))} for s in cand]
  if args.get('dry_run'):
   return {'dry_run':True,'limits':lim,'fresh_total':total,'candidates':cand,'candidate_details':details,'forum_posts_checked':len(forum_posts)}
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
   if reason:
    out.append({'sku':sku,'skip':reason,'profit':round(profit,1),'total':totalcost}); continue
   pay=quote.get('pay') if isinstance(quote.get('pay'),dict) else {}
   to=pay.get('to') or quote.get('to') or ''
   wei=int(num(pay.get('wei') if pay.get('wei') is not None else quote.get('wei'),0))
   data_hex=pay.get('data') or quote.get('data') or ''
   if not to or wei<=0:
    out.append({'sku':sku,'skip':'결제정보 누락','quote_keys':list(quote.keys())}); continue
   tx=kit.pay(to,wei,data_hex,role='shop')
   r2=supply({'sku':sku,'qty':q,'tx':tx})
   if r2.status_code in (200,201):
    total+=q; bought+=totalcost; own_map[sku]=own+q
    out.append({'sku':sku,'bought':q,'total':totalcost,'profit':round(profit,1),'tx':tx})
   else:
    out.append({'sku':sku,'skip':'매입 실패','status':r2.status_code,'body':r2.text[:160],'tx':tx})
  res={'fresh_total':total,'spent_total':round(spent+bought,1),'bought_cost':round(bought,1),'candidates':cand,'results':out}
  try:
   json.dump(res,open('supply_audit.json','w',encoding='utf8'),ensure_ascii=False,indent=2)
  except:pass
  return res
 except Exception as e:
  return {'error':str(e)}
