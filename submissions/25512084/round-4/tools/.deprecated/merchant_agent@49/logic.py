import httpx,re,time,uuid,json,os
ALIASES={'water':['생수','물','water'],'sprouts':['콩나물','sprout','sprouts','bean sprouts'],'eggs':['계란','달걀','egg','eggs'],'bread':['빵','단팥빵','bread','bun'],'kimchi':['김치','총각김치','kimchi'],'spinach':['시금치','spinach'],'rice':['쌀','현미','rice'],'chwinamul':['취나물','참취','chwinamul'],'tea':['차','녹차','홍차','보리차','옥수수차','tea'],'coffee':['커피','coffee'],'soy':['두유','soy milk'],'tofu':['두부','tofu'],'sweetpotato':['고구마','고구마스틱','sweetpotato']}
PART=['은','는','이','가','을','를','도','만','에','에서','와','과','로','으로','의','요','랑','하고']
def toks(s): return re.findall(r'[가-힣]+|[a-z]+',str(s).lower())
def match(s,a):
 t=toks(s); q=toks(a)
 if len(q)>1:return all(x in t for x in q)
 return any(w==a or (w.startswith(a) and w[len(a):] in PART) for w in t)
def group(s):
 hit=[]
 for k,als in ALIASES.items():
  if any(match(s,a) for a in als):hit.append((max(len(a) for a in als if match(s,a)),k))
 return sorted(hit,reverse=True)[0][1] if hit else None
def rows(x):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in ('items','catalog','products','units'):
   if isinstance(x.get(k),list):return x[k]
 return []
def log(x):
 try:
  os.makedirs('logs',exist_ok=True)
  open('logs/customer_activity.jsonl','a',encoding='utf8').write(json.dumps(x,ensure_ascii=False)+'\n')
 except:pass
def run(args,kit):
 q=str(args.get('text') or ''); task=args.get('task_id'); wanted=group(q)
 m=re.search(r'(?i)G[0-9a-f]{8}',q); sku=m.group(0).lower() if m else None
 b=re.search(r'(?:예산|최대|이하|까지|budget)\s*[:：]?\s*([\d,]+)',q,re.I); budget=int(b.group(1).replace(',','')) if b else None
 lm=re.search(r'(\d+)\s*(시간|일|hours?|days?)',q,re.I); life=int(lm.group(1))*(86400 if lm and lm.group(2) in ('일','days') else 3600) if lm else 0
 now=time.time()
 try:
  with httpx.Client(timeout=15) as c:
   cat=rows(c.get(kit.market.rstrip('/')+'/api/catalog').json())
   inv=rows(c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')}).json())
  names={str(x.get('sku','')).lower():str(x.get('name','')) for x in cat if isinstance(x,dict)}; found=[]
  for u in inv:
   if not isinstance(u,dict):continue
   s=str(u.get('sku','')).lower(); full=names.get(s,'')+' '+str(u.get('name',''))
   if sku and s!=sku:continue
   if not sku and (not wanted or group(full)!=wanted):continue
   left=float(u.get('expires_at',1e30))-now
   if left<=life:continue
   p=int(u.get('list_price',u.get('price',0)) or 0); cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0)
   if budget is not None:p=min(p,budget)
   if p<=0 or p-p//100-210<=0:continue
   if left>86400 and p-p//100-210<=cost:continue
   found.append((left,u,p))
  if not found:
   log({'task_id':task,'outcome':'rejected','request':q[:2000]});return {'reply':'요청하신 상품과 조건을 만족하는 재고가 없습니다. 체크아웃은 발급하지 않았습니다.','state':'input_required'}
  left,u,p=min(found,key=lambda x:x[0]); payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':str(task or uuid.uuid4().hex),'currency':'credits','iat':int(now),'unit':u.get('unit')}
  if u.get('cert') is not None:payload['cert']=u['cert']
  jwt=kit.sign_jwt(payload,'shop');log({'task_id':task,'outcome':'checkout_issued','sku':u['sku'],'price':p})
  return {'reply':f'{u.get("name",u["sku"])} | {p:,}크레딧 | 잔여 {int(left//3600)}시간. 체크아웃으로 결제해 주세요.','data':{'checkout':jwt,'item':u['sku'],'price':p},'state':'completed'}
 except Exception as e:
  return {'reply':'현재 주문 확인이 지연되고 있습니다. 잠시 후 다시 요청해 주세요.','state':'input_required'}
