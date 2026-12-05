import httpx,json,math,time

def get(path,kit):
 r=httpx.get(kit.market+path,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
 try:return r.json()
 except:return {}
def unwrap(v):
 if isinstance(v,dict):
  for k in ('result','data'):
   if k in v and isinstance(v[k],(dict,list)): return v[k]
 return v
def run(args,kit):
 inv=unwrap(get('/api/inventory',kit)); cat=unwrap(get('/api/catalog',kit)); dem=unwrap(get('/api/demand',kit))
 items=cat.get('items',cat.get('catalog',cat.get('units',[]))) if isinstance(cat,dict) else cat
 if not isinstance(items,list): return {'ok':False,'error':'카탈로그 형식 오류'}
 now=int(time.time()); rest=inv.get('restock',{}) if isinstance(inv,dict) else {}
 opens=rest.get('opens_at'); closes=rest.get('closes_at')
 try: remaining=float(closes)-now if closes is not None else 999
 except: remaining=999
 demand=json.dumps(dem,ensure_ascii=False); existing=json.dumps(inv,ensure_ascii=False)
 groups=[('쌀',['쌀','rice']),('보리차',['보리차']),('커피',['커피','coffee']),('국수',['국수','면']),('장류',['장류','된장','고추장','찌개']),('해조류',['해조류','김','미역']),('과자',['과자','스낵']),('계란',['계란','달걀','egg'])]
 def text(x): return json.dumps(x,ensure_ascii=False).lower()
 def group(x):
  s=text(x)
  for name,words in groups:
   if any(w.lower() in s for w in words): return name
  return None
 def fresh(g,x): return g=='계란' or any(w in text(x) for w in ('빵','채소','신선'))
 def cost(x): return int(x.get('cost',x.get('wholesale_price',x.get('price',0))) or 0)
 def grade(x): return str(x.get('grade',x.get('quality',''))).upper()
 candidates=[]
 for x in items:
  g=group(x); c=cost(x)
  if not g or not c or grade(x)=='C': continue
  q=1 if fresh(g,x) else min(5,max(3,math.ceil(10000/c)))
  if fresh(g,x): q=min(2,q)
  score=(100 if any(w.lower() in demand.lower() and w.lower() in text(x) for _,ws in groups for w in ws) else 0)
  score+=max(0,50-c//1000)
  candidates.append((score,g,x,q,c))
 candidates.sort(key=lambda z:z[0],reverse=True)
 chosen=[]; used=set(); total=0
 for row in candidates:
  score,g,x,q,c=row
  if g in used: continue
  if total+q*c>300000: continue
  chosen.append(row); used.add(g); total+=q*c
  if len(chosen)>=8: break
 # prefer at least 5, but never exceed budget or C grade
 plan=[{'sku':x.get('sku'),'name':x.get('name'),'category':g,'qty':q,'unit_estimate':c,'estimated':q*c} for _,g,x,q,c in chosen]
 if len(plan)<5: return {'ok':False,'error':'서로 다른 품목군 5종 후보 부족','purchases':plan,'total_estimated':total}
 result={'ok':True,'dry_run':bool(args.get('dry_run') or not rest.get('open')),'window_open':bool(rest.get('open')),'seconds_remaining':remaining,'purchases':plan,'total_estimated':total}
 if result['dry_run'] or remaining<30: return result
 out=[]
 for z in plan:
  r=httpx.post(kit.market+'/api/supply',json={'sku':z['sku'],'qty':z['qty']},headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
  if r.status_code!=402: out.append({'sku':z['sku'],'status':r.status_code}); continue
  b=r.json(); q=b.get('quote',b); p=q.get('pay',q)
  tx=kit.pay(p['to'],int(p['wei']),'0x'+str(p.get('data','')).replace('0x',''),role='shop')
  d=httpx.post(kit.market+'/api/supply',json={'quote':q.get('quote',q),'tx_hash':tx},headers={'authorization':'Bearer '+kit.token('shop')},timeout=30)
  out.append({'sku':z['sku'],'qty':z['qty'],'status':d.status_code,'result':d.json() if d.text else {}})
  time.sleep(10)
 return {'ok':any(x.get('status',0)<300 for x in out),'plan':plan,'purchases':out,'total_estimated':total}
