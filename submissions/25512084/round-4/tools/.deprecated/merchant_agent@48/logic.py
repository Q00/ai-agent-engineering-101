import httpx,re,time,uuid,json,os
G={'water':('생수','물','water'),'sprouts':('콩나물','sprout','sprouts'),'eggs':('계란','달걀','egg','eggs'),'bread':('빵','bread'),'kimchi':('김치','kimchi'),'spinach':('시금치','spinach'),'tofu':('두부','tofu'),'sweetpotato':('고구마','sweetpotato')}
def n(x): return re.sub(r'[^0-9a-z가-힣]','',str(x).lower())
def rows(x):
 if isinstance(x,list): return x
 if isinstance(x,dict):
  for k in ('items','catalog','products','units'):
   if isinstance(x.get(k),list): return x[k]
 return []
def grp(x):
 z=n(x)
 for k,a in G.items():
  if any(n(v) in z for v in a): return k
 return None
def log(k,x):
 try:
  os.makedirs('logs',exist_ok=True)
  with open('logs/customer_activity.jsonl','a',encoding='utf8') as f:f.write(json.dumps(x,ensure_ascii=False)+'\n')
 except Exception: pass
def run(args,kit):
 q=str(args.get('text') or ''); task=args.get('task_id'); whole=q+' '+str(args.get('history') or '')
 wanted=grp(q) or grp(whole); sm=re.search(r'(?i)(?:sku\s*[:#]?\s*)?(G[0-9a-f]{8})',q); sku0=sm.group(1).lower() if sm else None
 bm=re.search(r'(?:예산|최대|이하|까지|budget)\s*[:：]?\s*([\d,]+)',q,re.I); bud=int(bm.group(1).replace(',','')) if bm else None
 lm=re.search(r'(\d+)\s*(시간|일|hours?|days?)',q,re.I); life=int(lm.group(1))*(86400 if lm and lm.group(2) in ('일','days') else 3600) if lm else 0
 base={'time':int(time.time()),'task_id':task,'request':q[:2000]}
 try:
  with httpx.Client(timeout=15) as c:
   ca=c.get(kit.market.rstrip('/')+'/api/catalog'); ca.raise_for_status(); catalog=rows(ca.json())
   iv=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')}); iv.raise_for_status(); inv=rows(iv.json())
  names={str(x.get('sku','')).lower():str(x.get('name','')) for x in catalog if isinstance(x,dict)}; now=time.time(); found=[]
  for u in inv:
   if not isinstance(u,dict): continue
   s=str(u.get('sku','')).lower(); full=names.get(s,'')+' '+str(u.get('name',''))
   if sku0 and s!=sku0: continue
   if not sku0 and (not wanted or grp(full)!=wanted): continue
   left=float(u.get('expires_at',1e30))-now
   if left<=life: continue
   p=int(u.get('list_price',u.get('price',0)) or 0); cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0)
   if bud is not None: p=min(p,bud)
   if p<=0 or p-p//100-210<=0 or (left>86400 and p-p//100-210<=cost): continue
   found.append((u,p,left))
  if not found:
   log(kit,dict(base,outcome='rejected')); return {'reply':'요청하신 상품과 조건을 만족하는 재고가 없습니다. 체크아웃은 발급하지 않았습니다.','state':'input_required'}
  u,p,left=min(found,key=lambda x:x[2]); payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':str(task or uuid.uuid4().hex),'currency':'credits','iat':int(now),'unit':u.get('unit')}
  if u.get('cert') is not None: payload['cert']=u['cert']
  jwt=kit.sign_jwt(payload,'shop'); log(kit,dict(base,outcome='checkout_issued',sku=u['sku'],price=p))
  return {'reply':f'{u.get("name",u["sku"])} | {p:,}크레딧 | 잔여 {int(left//3600)}시간. 체크아웃으로 결제해 주세요.','data':{'checkout_jwt':jwt},'state':'completed'}
 except Exception as e:
  log(kit,dict(base,outcome='error',reason=type(e).__name__)); return {'reply':'재고 확인에 문제가 있어요. 잠시 뒤 다시 문의해 주세요.','state':'input_required'}
