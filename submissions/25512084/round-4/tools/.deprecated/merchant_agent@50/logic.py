import httpx,re,time,uuid,json,os
ALIASES={'water':['생수','물','water'],'sprouts':['콩나물','sprout','sprouts'],'eggs':['계란','달걀','egg','eggs'],'bread':['빵','단팥빵','bread'],'kimchi':['김치','총각김치','kimchi'],'spinach':['시금치','spinach'],'tofu':['두부','tofu'],'sweetpotato':['고구마','고구마스틱','sweetpotato']}
def toks(x): return re.findall(r'[가-힣]+|[a-z]+',str(x).lower())
def group(x):
 t=toks(x)
 for k,aa in ALIASES.items():
  if any(a in t or any(w.startswith(a) for w in t) for a in aa): return k
 return None
def rows(x):
 if isinstance(x,list): return x
 if isinstance(x,dict):
  for k in ('items','catalog','products','units'):
   if isinstance(x.get(k),list): return x[k]
 return []
def log(x):
 try:
  os.makedirs('logs',exist_ok=True)
  with open('logs/customer_activity.jsonl','a',encoding='utf8') as f:f.write(json.dumps(x,ensure_ascii=False)+'\n')
 except Exception: pass
def run(args,kit):
 q=str(args.get('text') or ''); task=args.get('task_id'); now=time.time(); wanted=group(q)
 sm=re.search(r'(?i)G[0-9a-f]{8}',q); sku=sm.group(0).lower() if sm else None
 bm=re.search(r'(?:예산|최대|이하|까지|budget)\s*[:：]?\s*([\d,]+)',q,re.I); budget=int(bm.group(1).replace(',','')) if bm else None
 gm=re.search(r'(?:등급|grade)\s*([ABC])',q,re.I); grade=gm.group(1).upper() if gm else None
 em=re.search(r'(20|40)\s*(?:구|개|eggs?)',q,re.I); pack=em.group(1) if em else None
 try:
  with httpx.Client(timeout=15) as c:
   cat=rows(c.get(kit.market.rstrip('/')+'/api/catalog').json())
   inv=rows(c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')}).json())
  names={str(x.get('sku','')).lower():x for x in cat if isinstance(x,dict)}; found=[]
  for u in inv:
   if not isinstance(u,dict): continue
   s=str(u.get('sku','')).lower(); c=names.get(s,{})
   full=str(c.get('name',''))+' '+str(u.get('name',''))
   if sku and s!=sku or not sku and wanted and group(full)!=wanted: continue
   ug=str(u.get('grade',c.get('grade','')) or '').upper()
   if grade and ug!=grade: continue
   if pack and not re.search(r'(?<!\d)'+pack+r'\s*(?:구|개|eggs?)',full,re.I): continue
   left=float(u.get('expires_at',1e30))-now
   if left<=0: continue
   p=int(u.get('list_price',u.get('price',0)) or 0); cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0)
   if budget is not None and p>budget:p=budget
   if p<=0 or p-p//100-210<=0 or (left>86400 and p-p//100-210<=cost):continue
   found.append((left,u,p,c,ug))
  if not found:
   log({'time':int(now),'task':task,'source':'merchant','request':q[:2000],'outcome':'rejected','SKU':sku,'price':None,'error':'no_matching_inventory'})
   return {'reply':'요청하신 상품·등급·규격·예산을 만족하는 재고가 없습니다.','state':'input_required'}
  left,u,p,c,ug=min(found,key=lambda z:z[0]); payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':str(task or uuid.uuid4().hex),'currency':'credits','iat':int(now),'unit':u.get('unit')}
  cert=u.get('cert',c.get('cert'))
  if cert is not None: payload['cert']=cert
  if ug: payload['grade']=ug
  jwt=kit.sign_jwt(payload,'shop'); log({'time':int(now),'task':task,'source':'merchant','request':q[:2000],'outcome':'checkout_issued','SKU':u['sku'],'price':p,'error':None})
  return {'reply':f'{u.get("name",c.get("name",u["sku"]))} | {p:,}크레딧 | 잔여 {int(left//3600)}시간. 체크아웃으로 결제해 주세요.','data':{'checkout_jwt':jwt,'item':u['sku'],'price':p},'state':'completed'}
 except Exception as e:
  log({'time':int(now),'task':task,'source':'merchant','request':q[:2000],'outcome':'error','SKU':sku,'price':None,'error':str(e)[:200]})
  return {'reply':'현재 주문 확인이 지연되고 있습니다. 잠시 후 다시 요청해 주세요.','state':'input_required'}
