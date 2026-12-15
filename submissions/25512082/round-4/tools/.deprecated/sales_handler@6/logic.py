import json,os,re,time,fcntl,httpx,uuid
BUY=re.compile(r'살게요|사겠습니다|구매할게요|구매하겠습니다|주문할게요|주문하겠습니다|결제할게요|결제하겠습니다')
BAD=re.compile(r'[?？]|문의|궁금|얼마|가격|할인|깎|흥정|취소|안\s*살|말아|\d[\d,]*\s*(?:원|크레딧)')
QTY=re.compile(r'(\d+)\s*(개|병|팩|박스|봉|세트|kg|구|장)')
MONEY=re.compile(r'([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{3,})\s*(?:원|크레딧)')
SKU=re.compile(r'\bG[0-9A-Za-z]+\b')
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
 out=[]
 if isinstance(p,dict):
  for k,v in p.items():
   if isinstance(v,dict):z=dict(v);z.setdefault('sku',k.split('/')[0]);out.append(z)
 return out
def resolve(text,hist,card):
 ps=products(card);found={}
 for p in ps:
  s=str(p.get('sku',''));n=str(p.get('name',''))
  if s and (s in SKU.findall(text) or (n and n in text)):found[s]=p
 if len(found)==1:return next(iter(found.values()))
 if found:return None
 y=next((x['you'] for x in reversed(hist) if isinstance(x,dict) and isinstance(x.get('you'),str)),None)
 if not y:return None
 found={str(p.get('sku')):p for p in ps if p.get('sku') and (str(p['sku']) in y or (p.get('name') and str(p['name']) in y))}
 return next(iter(found.values())) if len(found)==1 else None
def price(p,hist):
 s=str(p.get('sku',''));n=str(p.get('name',''))
 y=next((x['you'] for x in reversed(hist) if isinstance(x,dict) and isinstance(x.get('you'),str) and (s in x['you'] or (n and n in x['you']))),None)
 if y:
  v=list(dict.fromkeys(int(x.replace(',','')) for x in MONEY.findall(y)))
  if len(v)==1:return v[0]
  if len(v)>1:return None
 try:return int(p.get('price'))
 except:return None
def issue(kit,task,sku,pr,now,inv,offers,issued,persist):
 avail={str(x['unit']):x for x in inv}
 for r in issued:
  if isinstance(r,dict) and str(r.get('task_id'))==task and r.get('unit') in avail and r.get('unit') in offers and int(r.get('price',-1))==pr and r.get('jwt'):
   return {'reply':'결제서를 다시 보내드립니다. buy에는 agent quick_shelf만 사용해 주세요.','data':{'checkout_jwt':r['jwt']},'state':'input_required'}
 c=[]
 for u,x in avail.items():
  if u not in offers and pr-pr//100-210>=int(x['cost'])+300:c.append((int(x['cost']),u,x))
 if not c:return {'defer':True}
 _,u,x=sorted(c,key=lambda z:(z[0],z[1]))[0]
 oid=str(uuid.uuid4())
 payload={'id':oid,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':pr,'task':oid,'currency':'credits','iat':now,'unit':u,'cert':x.get('cert'),'claim':x.get('grade'),'warranty_hours':0}
 jwt=kit.sign_jwt(payload,'shop');offers[u]=now;issued.append({'task_id':task,'unit':u,'price':pr,'jwt':jwt})
 if persist:save('offers.json',offers);save('issued.json',issued)
 return {'reply':'결제서가 발급되었습니다. buy에는 agent quick_shelf만 사용해 주세요.','data':{'checkout_jwt':jwt},'state':'input_required'}
def run(args,kit):
 text=str(args.get('text') or '');hist=args.get('history') or [];task=str(args.get('task_id') or '')
 if not task or not BUY.search(text) or BAD.search(text) or any(int(n)!=1 for n,_ in QTY.findall(text)):return {'defer':True}
 if kit.testing:m=args.get('_mock') or {};raw=m.get('inventory',[]);offers=dict(m.get('offers') or {});issued=list(m.get('issued') or []);card=m.get('card') or {}
 else:
  card=load('card.json',{});r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10);r.raise_for_status();raw=r.json()
 p=resolve(text,hist,card);pr=price(p,hist) if p else None
 if not p or pr is None:return {'defer':True}
 now=int(time.time());sku=str(p.get('sku'));inv=[]
 for x in items(raw):
  try:
   if str(x.get('sku'))==sku and x.get('unit') and x.get('grade') is not None and int(x['expires_at'])-now>=3600:inv.append(x)
  except:pass
 if kit.testing:return issue(kit,task,sku,pr,now,inv,offers,issued,False)
 with open('offers.json.lock','a+',encoding='utf-8') as f:
  fcntl.flock(f,fcntl.LOCK_EX);offers=load('offers.json',{});issued=load('issued.json',[])
  if isinstance(issued,dict):issued=issued.get('issued',[])
  return issue(kit,task,sku,pr,now,inv,offers,issued,True)
