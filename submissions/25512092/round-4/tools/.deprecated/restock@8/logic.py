import httpx,json,math,time
def get(p,k):
 r=httpx.get(k.market+p,headers={'authorization':'Bearer '+k.token('shop')},timeout=20)
 try:return r.json()
 except:return {}
def run(a,k):
 def u(v):
  if isinstance(v,dict):
   for z in ('result','data'):
    if isinstance(v.get(z),(dict,list)): return v[z]
  return v
 inv=u(get('/api/inventory',k)); cat=u(get('/api/catalog',k)); dem=u(get('/api/demand',k)); xs=cat.get('items',cat.get('catalog',cat.get('units',[]))) if isinstance(cat,dict) else cat
 if not isinstance(xs,list): return {'ok':False,'purchases':[],'error':'catalog'}
 gs=[('쌀',['쌀','rice']),('보리차',['보리차']),('커피',['커피','coffee']),('국수',['국수','면']),('장류',['장류','된장','고추장','찌개']),('해조류',['해조류','김','미역']),('과자',['과자','스낵']),('계란',['계란','달걀','egg'])]; ds=json.dumps(dem,ensure_ascii=False).lower()
 def t(x): return json.dumps(x,ensure_ascii=False).lower()
 def g(x):
  for n,w in gs:
   if any(q in t(x) for q in w): return n
 def c(x): return int(x.get('cost',x.get('wholesale_price',x.get('price',0))) or 0)
 cand=[]
 for x in xs:
  n=g(x); v=c(x)
  if not n or not v or str(x.get('grade',x.get('quality',''))).upper()=='C': continue
  fresh=n=='계란' or any(q in t(x) for q in ('빵','채소','신선')); q=1 if fresh else min(5,max(3,math.ceil(10000/v)))
  cand.append((100 if t(x) in ds else 0,n,x,q,v))
 cand.sort(reverse=True,key=lambda z:z[0]); chosen=[]; used=set(); total=0
 for _,n,x,q,v in cand:
  if n in used or total+q*v>300000: continue
  chosen.append({'sku':x.get('sku'),'name':x.get('name'),'category':n,'qty':q,'estimated':q*v}); used.add(n); total+=q*v
  if len(chosen)==8: break
 if not chosen:return {'ok':False,'purchases':[],'total_estimated':0,'error':'조건에 맞는 후보 없음'}
 r=inv.get('restock',{}) if isinstance(inv,dict) else {}; rem=float(r.get('closes_at',time.time()+999))-time.time() if r.get('closes_at') else 999
 if a.get('dry_run') or not r.get('open') or rem<30:return {'ok':True,'dry_run':True,'purchases':chosen,'total_estimated':total}
 out=[]
 for z in chosen:
  q=httpx.post(k.market+'/api/supply',json={'sku':z['sku'],'qty':z['qty']},headers={'authorization':'Bearer '+k.token('shop')},timeout=20)
  if q.status_code!=402:out.append({'sku':z['sku'],'status':q.status_code});continue
  b=q.json(); quote=b.get('quote',b); p=quote.get('pay',quote); tx=k.pay(p['to'],int(p['wei']),'0x'+str(p.get('data','')).replace('0x',''),role='shop'); d=httpx.post(k.market+'/api/supply',json={'quote':quote.get('quote',quote),'tx_hash':tx},headers={'authorization':'Bearer '+k.token('shop')},timeout=30); out.append({'sku':z['sku'],'status':d.status_code}); time.sleep(10)
 return {'ok':any(x['status']<300 for x in out),'purchases':out,'plan':chosen,'total_estimated':total}