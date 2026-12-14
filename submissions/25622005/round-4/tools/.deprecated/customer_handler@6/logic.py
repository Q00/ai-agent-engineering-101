import httpx,json,re,time

def get(d,*ks,default=''):
 for k in ks:
  if isinstance(d,dict) and d.get(k) is not None:return d[k]
 return default

def rows(x):
 if isinstance(x,list): return x
 if isinstance(x,dict):
  for k in ('inventory','stock','items','units','results'):
   if isinstance(x.get(k),list): return x[k]
  return [x] if 'sku' in x else []
 return []

def run(args,kit):
 text=str(args.get('text','')); now=time.time()
 if any(w in text for w in ('흥정','할인','깎아','비싸','환불','불만','반품')): return {'defer':True}
 try:
  inv=[{'sku':'SKU1','item':'생수','unit':'U1','claim':'B'},{'sku':'SKU1','item':'생수','unit':'U2','claim':'B'},{'sku':'EGG','item':'계란','unit':'E1','claim':'A'}] if kit.testing else rows(httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json())
 except: inv=[]
 try: reserved={} if kit.testing else json.load(open('reservations.json',encoding='utf8'))
 except: reserved={}
 prices={('생수','A'):5550,('생수','B'):4280,('생수','C'):3120,('햅쌀','A'):17920,('햅쌀','C'):9160,('계란','A'):10180,('계란','B'):7550,('계란','C'):4560,('부추','A'):9300,('부추','B'):6640,('쌈채소','B'):7870,('사과','B'):6450,('사과','C'):4800}
 avail=[d for d in inv if str(get(d,'unit','unit_id','id')) not in reserved and float(get(d,'qty','quantity','available',default=1) or 0)>0]
 grade_req=re.search(r'([ABC])\s*등급',text,re.I)
 want=grade_req.group(1).upper() if grade_req else None
 names=sorted(set(str(get(d,'item','name','product')) for d in avail if get(d,'item','name','product')))
 chosen=None
 for d in avail:
  n=str(get(d,'item','name','product')); g=str(get(d,'claim','grade')).upper()
  if n and n in text and (want is None or g==want): chosen=d; break
 if chosen is None:
  lines=[]
  for n in names:
   gs=[]
   for d in avail:
    g=str(get(d,'claim','grade')).upper(); p=prices.get((n,g))
    if str(get(d,'item','name','product'))==n and p and g not in gs: gs.append(f'{g}등급 {p} credits')
   if gs: lines.append(n+': '+', '.join(gs))
  return {'reply':('현재 가격은 '+'; '.join(lines)+'입니다. 품목과 등급을 확인해 주세요.') if lines else '현재 재고가 없습니다.','state':'input_required'}
 name=str(get(chosen,'item','name','product')); grade=str(get(chosen,'claim','grade')).upper(); price=prices.get((name,grade))
 if price is None:return {'reply':f'{name} {grade}등급 가격을 확인 중입니다.','state':'input_required'}
 buy=bool(re.search(r'(주문|구매|살게|사고 싶|주세요|구입)',text))
 if not buy:return {'reply':f'{name} {grade}등급 가격은 {price} credits입니다. 구매하시려면 주문 의사를 말씀해 주세요.','state':'input_required'}
 unit=str(get(chosen,'unit','unit_id','id')); sku=str(get(chosen,'sku','id'))
 p={'id':sku+str(int(now*1000)),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':args.get('task_id','a2a'),'currency':'credits','iat':int(now),'unit':unit,'warranty_hours':0,'claim':grade}
 jwt=kit.sign_jwt(p,'shop'); reserved[unit]=now
 if not kit.testing: json.dump(reserved,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
 return {'reply':f'{name} {grade}등급 가격은 {price} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':price,'item':name,'claim':grade,'unit':unit},'state':'completed'}