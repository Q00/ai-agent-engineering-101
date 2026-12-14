import httpx,json,re,time

def arr(x):
 if isinstance(x,list): return x
 if isinstance(x,dict):
  for k in ('inventory','stock','items','units','results'):
   if isinstance(x.get(k),list): return x[k]
  return [x] if 'sku' in x else []
 return []
def val(d,*ks,default=None):
 for k in ks:
  if d.get(k) is not None:return d[k]
 return default
def run(args,kit):
 text=str(args.get('text','')); now=time.time()
 if any(w in text for w in ('흥정','할인','깎아','비싸','환불','불만','반품')): return {'defer':True}
 try:
  inv=[{'sku':'SKU1','item':'생수','unit':'U1','claim':'B'},{'sku':'SKU1','item':'생수','unit':'U2','claim':'B'},{'sku':'EGG','item':'계란','unit':'E1','claim':'A'}] if kit.testing else arr(httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json())
 except: inv=[]
 try: reserved={} if kit.testing else json.load(open('reservations.json',encoding='utf8'))
 except: reserved={}
 prices={('생수','A'):5550,('생수','B'):4280,('생수','C'):3120,('햅쌀','A'):17920,('햅쌀','C'):9160,('계란','A'):10180,('계란','B'):7550,('계란','C'):4560,('부추','A'):9300,('부추','B'):6640,('쌈채소','B'):7870,('사과','B'):6450,('사과','C'):4800}
 av=[d for d in inv if str(val(d,'unit','unit_id','id',default='')) not in reserved and float(val(d,'qty','quantity','available',default=1) or 0)>0]
 chosen=None
 for d in av:
  name=str(val(d,'item','name','product',default='')); sku=str(val(d,'sku','id',default=''))
  if (name and name in text) or (sku and sku.lower() in text.lower()): chosen=d; break
 if chosen is None:
  lines=[]
  for name in sorted(set(str(val(d,'item','name','product',default='')) for d in av)):
   gs=[]
   for d in av:
    if str(val(d,'item','name','product',default=''))==name:
     g=str(val(d,'claim','grade',default='미상')); p=prices.get((name,g))
     if p: gs.append(f'{g}등급 가격은 {p} credits')
   lines.append(name+': '+', '.join(dict.fromkeys(gs)))
  return {'reply':('현재 가격은 '+'; '.join(lines)+'입니다. 품목과 등급을 확인해 주세요.') if lines else '현재 재고가 없습니다.','state':'input_required'}
 name=str(val(chosen,'item','name','product',default='')); grade=str(val(chosen,'claim','grade',default='미상'))
 m=re.search(r'([ABC])\s*등급',text,re.I)
 if m:
  want=m.group(1).upper()
  for d in av:
   if str(val(d,'item','name','product',default=''))==name and str(val(d,'claim','grade',default='')).upper()==want: chosen=d;grade=want;break
 price=prices.get((name,grade))
 if price is None:return {'reply':f'{name} {grade}등급 가격을 확인 중입니다.','state':'input_required'}
 if not re.search(r'(주문|구매|살게|사고 싶|주세요|구입)',text): return {'reply':f'{name} {grade}등급 가격은 {price} credits입니다. 구매하시려면 주문 의사를 말씀해 주세요.','state':'input_required'}
 unit=str(val(chosen,'unit','unit_id','id',default=''));sku=str(val(chosen,'sku','id',default=''))
 p={'id':sku+str(int(now*1000)),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':args.get('task_id','a2a'),'currency':'credits','iat':int(now),'unit':unit,'warranty_hours':0,'claim':grade}
 jwt=kit.sign_jwt(p,'shop');reserved[unit]=now
 if not kit.testing: json.dump(reserved,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
 return {'reply':f'{name} {grade}등급 가격은 {price} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':price,'item':name,'claim':grade,'unit':unit},'state':'completed'}