import httpx,json,re,math,time,os

def items(x):
 if isinstance(x,dict):
  for k in ('inventory','stock','items','units','results'):
   if isinstance(x.get(k),list): return x[k]
  return [x] if 'sku' in x or 'id' in x else []
 return x if isinstance(x,list) else []
def val(d,*ks,default=None):
 for k in ks:
  if isinstance(d,dict) and d.get(k) is not None:return d[k]
 return default
def num(x,default=1):
 try:return float(x)
 except:return default
def run(args,kit):
 text=str(args.get('text','')); data=args.get('data') or {}; now=time.time()
 try:
  if kit.testing: inv=[{'sku':'SKU1','item':'생수','unit':'U1','cost':3054,'claim':'B','expiry':now+1000},{'sku':'SKU1','item':'생수','unit':'U2','cost':3054,'claim':'B','expiry':now+2000},{'sku':'EGG','item':'계란','unit':'E1','cost':5000,'claim':'A','expiry':now+500}]
  else:
   r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); inv=items(r.json())
 except: inv=[]
 path='reservations.json'; reserved={}
 try:
  with open(path,encoding='utf-8') as f: reserved=json.load(f)
 except: pass
 reserved={k:v for k,v in reserved.items() if num(v,0)>now-600}
 av=[]
 for d in inv:
  if num(val(d,'qty','quantity','available',default=1),1)<=0: continue
  sku=str(val(d,'sku','id',default='')); item=str(val(d,'item','name','product',default=''))
  unit=str(val(d,'unit','unit_id','id',default=sku));
  if unit in reserved: continue
  av.append((d,sku,item,unit))
 if any(w in text for w in ('흥정','환불','불만','반품')): return {'defer':True}
 req=str(data.get('sku') or data.get('item') or '').strip()
 if not req:
  for _,sku,item,_ in av:
   if sku and sku.lower() in text.lower(): req=sku; break
  if not req:
   words=re.findall(r'[가-힣]{2,}|[A-Za-z][A-Za-z0-9_-]{2,}',text)
   for w in words:
    if any(w.lower() in (sku+' '+item).lower() for _,sku,item,_ in av): req=w; break
 hits=[z for z in av if req and (req.lower() in z[1].lower() or req.lower() in z[2].lower())]
 if not hits:
  listing=[]
  for d,sku,item,unit in av:
   c=num(val(d,'cost','unit_cost','wholesale_cost','price',default=0),0); p=max(math.ceil(c*1.4/10)*10,math.ceil((c+510)/.99/10)*10)
   listing.append(f'{item}({sku}) {val(d,"claim","grade",default="미상")}등급 {int(p)} credits')
  return {'reply':'현재 재고: '+('; '.join(listing) or '없음')+'. 원하시는 상품이나 SKU를 알려주세요.','state':'input_required'}
 hits.sort(key=lambda z:num(val(z[0],'expiry','expires_at','expiration',default=10**20),10**20))
 d,sku,item,unit=hits[0]; cost=num(val(d,'cost','unit_cost','wholesale_cost','price',default=0),0)
 price=max(math.ceil(cost*1.4/10)*10,math.ceil((cost+510)/.99/10)*10)
 claim=val(d,'claim','grade'); cert=val(d,'cert','certificate'); task=args.get('task_id') or 'a2a-'+str(int(now))
 p={'id':sku+'-'+str(int(now*1000)),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':int(price),'task':task,'currency':'credits','iat':int(now),'unit':unit,'warranty_hours':0}
 if cert is not None:p['cert']=cert
 if claim is not None:p['claim']=claim
 jwt=kit.sign_jwt(p,'shop'); reserved[unit]=now
 with open(path,'w',encoding='utf-8') as f: json.dump(reserved,f,ensure_ascii=False)
 return {'reply':f'{item} {sku} {claim or "미상"} 등급, {int(price)} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':int(price),'item':item,'claim':claim,'unit':unit},'state':'completed'}
