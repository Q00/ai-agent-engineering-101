import httpx,re,time,uuid,json,os
K=['egg','eggs','계란','달걀','빵','콩나물','김치','시금치','쌀','생수','물','두부','고구마','커피','두유','차','녹차','홍차','보리차','옥수수차','취나물','참취']
ALIASES=[('egg','eggs','계란','달걀'),('물','생수','water'),('차','tea','녹차','홍차','보리차','옥수수차'),('취나물','참취','chwinamul'),('콩나물','sprout','sprouts')]
def norm(s):return re.sub(r'[^0-9a-z가-힣]','',str(s).lower())
def budget(s):
 for p in [r'(?:예산|최대|이하|까지|이내)\s*[:：]?\s*(\d[\d,]*)\s*(만원|만|천원|천)?',r'(\d[\d,]*)\s*(만원|만|천원|천)?\s*(?:credits|크레딧|원)']:
  m=re.search(p,s,re.I)
  if m:return int(m[1].replace(',',''))*(10000 if m[2] in ('만원','만') else 1000 if m[2] in ('천원','천') else 1)
 return None
def rows(v):
 if isinstance(v,list):return v
 if isinstance(v,dict):
  for k in ('items','catalog','products','units'):
   if isinstance(v.get(k),list):return v[k]
 return []
def logrow(kit,row):
 try:
  os.makedirs('logs',exist_ok=True)
  with open('logs/customer_activity.jsonl','a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n')
 except Exception:pass
def run(args,kit):
 q=str(args.get('text') or '');hist=args.get('history') or [];parts=[]
 def walk(x):
  if isinstance(x,str):parts.append(x)
  elif isinstance(x,dict):
   for k,v in x.items():
    if k in ('them','you','text','content','message','body'):walk(v)
  elif isinstance(x,list):
   for y in x:walk(y)
 walk(hist);whole=' '.join(parts+[q]);z=norm(whole);req=[x for x in K if norm(x) in z]
 sm=re.search(r'(?i)SKU\s*[:#]?\s*([a-z0-9_-]+)|\bG[0-9a-f]{8}\b',q);want=(sm.group(1) or sm.group(0)).lower() if sm else None
 neg=r'(?:원하지|싫|거부|피하|아니|사지\s*않|구매\s*않|불원|not\s+(?:wanted|acceptable)|avoid|reject|do\s+not\s+want|don.t\s+want)'
 grades=list(re.finditer(r'(?i)(?:grade\s*[:=]?\s*([ABC])\b|([ABC])\s*등급)',whole));forbidden=set()
 for mm in grades:
  g=(mm.group(1) or mm.group(2)).upper();ctx=whole[max(0,mm.start()-24):min(len(whole),mm.end()+40)]
  if re.search(neg,ctx,re.I):forbidden.add(g)
 grade=next(((mm.group(1) or mm.group(2)).upper() for mm in grades if (mm.group(1) or mm.group(2)).upper() not in forbidden),None)
 mm=re.search(r'\b(\d+)\s*(?:eggs?|구|개입|개|pack)\b',whole,re.I);pkg=int(mm.group(1)) if mm else None
 mm=re.search(r'(?:최소\s*)?(\d+)\s*(시간|일|hours?|days?)',whole,re.I);life=int(mm.group(1))*(86400 if mm and mm.group(2).lower().startswith(('일','day')) else 3600) if mm else 0;bud=budget(whole);task=args.get('task_id');source='test' if getattr(kit,'testing',False) else ('inbound' if task else 'internal');base={'time':int(time.time()),'task_id':task,'source':source,'request':re.sub(r'(?i)(token|jwt|secret|authorization)\s*[:=]?\s*[^\s,;]+',r'\1 [REDACTED]',q)[:2000]}
 try:
  with httpx.Client(timeout=15) as c:
   cr=c.get(kit.market.rstrip('/')+'/api/catalog');cr.raise_for_status();catalog=rows(cr.json())
   ir=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});ir.raise_for_status();units=rows(ir.json())
  cat={str(x.get('sku','')).lower():str(x.get('name','')) for x in catalog if isinstance(x,dict) and x.get('sku')};now=time.time();found=[]
  for u in units:
   if not isinstance(u,dict) or not u.get('sku'):continue
   sku=str(u['sku']);name=str(u.get('name',''));cname=cat.get(sku.lower())
   if cname is None:continue
   hay=norm(name+' '+cname+' '+sku)
   if want and sku.lower()!=want:continue
   if not want:
    matched=bool(norm(cname) in z or norm(name) in z or any(norm(x) in z and norm(x) in hay for x in req))
    if not matched:
     matched=any(any(norm(t) in z for t in group) and any(norm(t) in hay for t in group) for group in ALIASES)
    if not matched:continue
   cert=u.get('cert');cd=cert.get('cert',{}) if isinstance(cert,dict) else {};g=str(u.get('grade') or u.get('claim') or (cd.get('grade') if isinstance(cd,dict) else '') or '').upper()
   if g in forbidden or (grade and g!=grade):continue
   if pkg:
    sizes=[u.get(k) for k in ('package_size','pack_size','quantity','size','count') if u.get(k) is not None]
    if sizes and pkg not in [int(x) for x in sizes if str(x).isdigit()]:continue
    if not sizes and not re.search(r'(?<!\d)'+str(pkg)+r'\s*(?:eggs?|구|개입|개|pack)?(?:\b|$)',name,re.I):continue
   left=float(u.get('expires_at',float('inf')))-now
   if left<=life:continue
   cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0);price=int(u.get('list_price',u.get('price',0)) or 0);urgent=left<=86400
   if urgent:price=min(price,max(213,int(price*.35)))
   elif left<=259200:price=min(price,max(cost+211,int(price*.70)))
   if bud is not None:price=min(price,bud)
   if price<=0 or price-price//100-210<=0 or (price-price//100-210<=cost and not urgent):continue
   found.append((u,price,left,g,cert,urgent))
  if not found:
   logrow(kit,dict(base,outcome='rejected',sku=None,price=None,reason='no catalog-matched stock or conditions'));return {'reply':'요청하신 상품과 조건을 만족하는 재고가 없습니다. 체크아웃은 발급하지 않았습니다.','state':'input_required'}
  u,p,left,g,cert,urgent=min(found,key=lambda x:(x[2],-x[1]));payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':str(task or uuid.uuid4().hex),'currency':'credits','iat':int(now),'unit':u.get('unit')}
  if cert is not None:payload['cert']=cert
  if u.get('claim') in ('A','B','C'):payload['claim']=u['claim']
  jwt=kit.sign_jwt(payload,'shop');logrow(kit,dict(base,outcome='checkout_issued',sku=str(u['sku']),price=p,reason=None))
  return {'reply':f'{u.get("name",u["sku"])} | 등급 {g or "정보 없음"} | {p:,}크레딧 | 잔여 {max(0,int(left//3600))}시간. 체크아웃으로 결제해 주세요.','data':{'checkout_jwt':jwt},'state':'completed'}
 except Exception as e:
  logrow(kit,dict(base,outcome='error',sku=None,price=None,reason=type(e).__name__));return {'reply':'재고 확인에 문제가 있어요. 잠시 뒤 다시 문의해 주세요.','state':'input_required'}