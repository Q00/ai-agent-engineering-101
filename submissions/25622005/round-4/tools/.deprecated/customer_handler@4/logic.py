import httpx,json,re,math,time

def items(x):
 if isinstance(x,dict):
  for k in ('inventory','stock','items','units','results'):
   if isinstance(x.get(k),list):return x[k]
  return [x] if 'sku' in x or 'id' in x else []
 return x if isinstance(x,list) else []
def v(d,*ks,default=None):
 for k in ks:
  if isinstance(d,dict) and d.get(k) is not None:return d[k]
 return default
def n(x,d=1):
 try:return float(x)
 except:return d
def run(args,kit):
 text=str(args.get('text','')); now=time.time()
 try:
  if kit.testing: inv=[{'sku':'SKU1','item':'생수','unit':'U1','cost':3054,'claim':'B','expiry':now+1000},{'sku':'SKU1','item':'생수','unit':'U2','cost':3054,'claim':'B','expiry':now+2000},{'sku':'EGG','item':'계란','unit':'E1','cost':5000,'claim':'A','expiry':now+500}]
  else: inv=items(httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json())
 except: inv=[]
 if any(w in text for w in ('흥정','할인','깎아','비싸','환불','불만','반품')):return {'defer':True}
 try: res=json.load(open('reservations.json',encoding='utf8'))
 except: res={}
 res={k:t for k,t in res.items() if n(t,0)>now-600}
 av=[]
 for d in inv:
  if n(v(d,'qty','quantity','available',default=1),1)<=0:continue
  sku=str(v(d,'sku','id',default='')); item=str(v(d,'item','name','product',default='')); unit=str(v(d,'unit','unit_id','id',default=sku))
  if unit not in res:av.append((d,sku,item,unit))
 req=''
 for _,sku,item,_ in av:
  if sku.lower() in text.lower() or item in text:req=sku;break
 if not req:
  return {'reply':'현재 재고: '+('; '.join(f'{it}({sk}) {v(d,"claim","grade",default="미상")}등급' for d,sk,it,u in av) or '없음')+'. 품목과 등급을 확인해 드릴게요. 구매하시려면 “주문할게요”라고 말씀해 주세요.','state':'input_required'}
 hits=[z for z in av if req.lower() in z[1].lower() or req.lower() in z[2].lower()]; hits.sort(key=lambda z:n(v(z[0],'expiry','expires_at',default=1e20),1e20))
 d,sku,item,unit=hits[0]; cost=n(v(d,'cost','unit_cost','wholesale_cost','price',default=0),0); price=max(math.ceil(cost*1.4/10)*10,math.ceil((cost+510)/.99/10)*10); grade=v(d,'claim','grade',default='미상')
 buy=any(w in text for w in ('주문','살게','구매','사고','주세요','구입'))
 if not buy:return {'reply':f'{item} {grade}등급 가격은 {int(price)} credits입니다. 구매하시려면 “{item} 주문할게요”라고 말씀해 주세요.','state':'input_required'}
 p={'id':sku+str(int(now*1000)),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':int(price),'task':args.get('task_id','a2a'),'currency':'credits','iat':int(now),'unit':unit,'warranty_hours':0,'claim':grade}
 jwt=kit.sign_jwt(p,'shop');res[unit]=now;json.dump(res,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
 return {'reply':f'{item} {grade}등급 {int(price)} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':int(price),'item':item,'claim':grade,'unit':unit},'state':'completed'}
