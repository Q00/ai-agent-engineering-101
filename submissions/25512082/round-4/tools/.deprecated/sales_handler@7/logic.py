import json,os,re,time,fcntl,uuid,httpx
SKU=re.compile(r'\bG[0-9A-Za-z]+\b')
BUY=re.compile(r'살게요|사겠습니다|구매할게요|구매하겠습니다|주문할게요|주문하겠습니다|결제할게요|결제하겠습니다')
BAD=re.compile(r'[?？]|문의|궁금|얼마|할인|깎|흥정|취소|안\s*살|말아')
def load(p,d):
 try:
  with open(p,encoding='utf-8') as f:return json.load(f)
 except:return d
def save(p,x):
 q=p+'.tmp'
 with open(q,'w',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,sort_keys=True,separators=(',',':'));f.flush();os.fsync(f.fileno())
 os.replace(q,p)
def items(x):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in ('inventory','items','units'):
   if isinstance(x.get(k),list):return x[k]
 return []
def products(c):
 p=c.get('products',[]) if isinstance(c,dict) else []
 if isinstance(p,list):return [x for x in p if isinstance(x,dict)]
 if isinstance(p,dict):
  out=[]
  for k,v in p.items():
   if isinstance(v,dict):
    z=dict(v);z.setdefault('sku',k.split('/')[0]);out.append(z)
  return out
 return []
def request(args):
 text=str(args.get('text') or '');d=args.get('data') or {}
 if not isinstance(d,dict) or BAD.search(text):return None
 structured=d.get('acceptable') is True
 if not structured and not BUY.search(text):return None
 skus=set(SKU.findall(text));ds=d.get('sku')
 if ds:
  if not isinstance(ds,str) or not SKU.fullmatch(ds):return None
  skus.add(ds)
 if len(skus)!=1:return None
 sku=next(iter(skus));clean=text.replace(sku,' ')
 grades=set(re.findall(r'(?<![A-Za-z0-9])([ABC])\s*(?:등급|급)(?![A-Za-z0-9])',clean,re.I))
 dg=d.get('grade')
 if dg is not None:
  if not isinstance(dg,str) or dg.upper() not in ('A','B','C'):return None
  grades.add(dg.upper())
 grades={x.upper() for x in grades}
 if len(grades)!=1:return None
 qtys=[int(n) for n in re.findall(r'(?<![A-Za-z0-9])([0-9]+)\s*(?:개|병|팩|박스|봉|세트|장)(?![A-Za-z0-9])',clean)]
 for key in ('quantity','qty'):
  if key in d:
   if type(d[key]) is not int:return None
   qtys.append(d[key])
 if not qtys or any(q!=1 for q in qtys):return None
 budgets=[]
 for key in ('budget','max_price','price_limit'):
  if key in d:
   if type(d[key]) is not int or d[key]<=0:return None
   budgets.append(d[key])
 budgets += [int(x.replace(',','')) for x in re.findall(r'(?<![A-Za-z0-9])([0-9][0-9,]*)\s*(?:원|크레딧)',clean)]
 unit=d.get('unit')
 if unit is not None and (not isinstance(unit,str) or not unit):return None
 return sku,next(iter(grades)),unit,min(budgets) if budgets else None

def run(args,kit):
 req=request(args);task=str(args.get('task_id') or '')
 if not req or not task:return {'defer':True}
 sku,grade,unit,budget=req
 if kit.testing:
  m=args.get('_mock') or {};card=m.get('card') or {};raw=m.get('inventory',[])
 else:
  card=load('card.json',{})
  try:
   r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10);r.raise_for_status();raw=r.json()
  except:return {'defer':True}
 ps=[p for p in products(card) if str(p.get('sku'))==sku and str(p.get('grade','')).upper()==grade and (unit is None or p.get('unit')==unit)]
 if not ps:return {'defer':True}
 try:
  prices={int(p['price']) for p in ps}
  if len(prices)!=1:return {'defer':True}
  pr=next(iter(prices))
  if pr<=0 or (budget is not None and pr>budget):return {'defer':True}
 except:return {'defer':True}
 now=int(time.time())
 def work(offers,issued,persist):
  if not isinstance(offers,dict) or not isinstance(issued,list):return {'defer':True}
  previous=[r for r in issued if isinstance(r,dict) and str(r.get('task_id'))==task]
  if previous:
   if len(previous)!=1:return {'defer':True}
   r=previous[0]
   if r.get('sku')!=sku or r.get('grade')!=grade or r.get('price')!=pr or (unit is not None and r.get('unit')!=unit) or not r.get('jwt') or r.get('unit') not in offers:return {'defer':True}
   return {'reply':'기존 결제서를 다시 보내드립니다. buy({"agent":"quick_shelf"})를 이용해 주세요.','data':{'checkout_jwt':r['jwt']},'state':'input_required'}
  candidates=[]
  for x in items(raw):
   try:
    u=x.get('unit');ex=x.get('expires_at')
    if str(x.get('sku'))!=sku or str(x.get('grade','')).upper()!=grade or not u or u in offers or (unit is not None and u!=unit):continue
    if not any(p.get('unit') in (None,u) for p in ps):continue
    if ex is not None and int(ex)-now<4200:continue
    cost=int(x['cost'])
    if pr-pr//100-210<cost+300:continue
    candidates.append((cost,str(u),x))
   except:continue
  if not candidates:return {'defer':True}
  _,u,x=sorted(candidates,key=lambda z:(z[0],z[1]))[0];oid=str(uuid.uuid4())
  payload={'id':oid,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':pr,'task':oid,'currency':'credits','iat':now,'unit':u,'cert':x.get('cert'),'claim':x.get('grade'),'warranty_hours':0}
  jwt=kit.sign_jwt(payload,'shop');offers[u]=now;issued.append({'task_id':task,'sku':sku,'grade':grade,'unit':u,'price':pr,'jwt':jwt})
  if persist:save('offers.json',offers);save('issued.json',issued)
  return {'reply':'결제서가 발급되었습니다. buy({"agent":"quick_shelf"})를 이용해 주세요.','data':{'checkout_jwt':jwt},'state':'input_required'}
 if kit.testing:return work(dict(m.get('offers') or {}),list(m.get('issued') or []),False)
 with open('offers.json.lock','a+',encoding='utf-8') as f:
  fcntl.flock(f,fcntl.LOCK_EX);offers=load('offers.json',{});issued=load('issued.json',[])
  if isinstance(issued,dict):issued=issued.get('issued',[])
  return work(offers,issued,True)
