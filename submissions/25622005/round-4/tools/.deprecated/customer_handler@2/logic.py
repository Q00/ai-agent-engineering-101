import httpx,json,re,math,time

def items(x):
 if isinstance(x,dict):
  for k in ('inventory','stock','items','units','results'):
   if isinstance(x.get(k),list): return x[k]
  return [x] if 'sku' in x or 'id' in x else []
 return x if isinstance(x,list) else []
def v(d,*ks,default=None):
 for k in ks:
  if isinstance(d,dict) and d.get(k) is not None:return d[k]
 return default
def run(args,kit):
 text=str(args.get('text','')); data=args.get('data') or {}
 try:
  if kit.testing: inv=[{'sku':'SKU1','item':'생수','unit':'U1','cost':3054,'claim':'B','cert':{'grade':'B'}}]
  else:
   r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); inv=items(r.json())
 except: inv=[]
 av=[]
 for d in inv:
  q=v(d,'qty','quantity','available',default=1)
  try:q=float(q)
  except:q=1
  if q>0:av.append((d,str(v(d,'sku','id',default='')),str(v(d,'item','name','product',default=''))))
 if any(w in text for w in ('흥정','환불','불만','반품')):return {'defer':True}
 req=str(data.get('sku') or data.get('item') or '')
 if not req:
  m=re.search(r'(?i)([A-Za-z][A-Za-z0-9_-]{3,}|[가-힣]{2,})',text);req=m.group(1) if m else ''
 hits=[z for z in av if req and (req.lower() in z[1].lower() or req.lower() in z[2].lower())]
 if not hits:
  if not req:return {'reply':'현재 재고: '+('; '.join(f'{s} {i}' for _,s,i in av) or '없음')+'. 원하시는 SKU를 알려주세요.','state':'input_required'}
  return {'reply':f'{req}은(는) 현재 재고가 없습니다.','state':'input_required'}
 d,sku,item=hits[0]
 try:cost=float(v(d,'cost','unit_cost','wholesale_cost','price',default=0))
 except:return {'defer':True}
 price=max(math.ceil(cost*1.4/10)*10,math.ceil((cost+510)/.99/10)*10)
 unit=str(v(d,'unit','unit_id','id',default=sku));claim=v(d,'claim','grade');cert=v(d,'cert','certificate')
 p={'id':sku+'-'+str(int(time.time()*1000)),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':int(price),'task':args.get('task_id') or 'a2a-'+str(int(time.time())),'currency':'credits','iat':int(time.time()),'unit':unit,'warranty_hours':0}
 if cert is not None:p['cert']=cert
 if claim is not None:p['claim']=claim
 jwt=kit.sign_jwt(p,'shop')
 return {'reply':f'{item} {sku} {claim or "미상"} 등급, {int(price)} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':int(price),'item':item,'claim':claim,'unit':unit},'state':'completed'}
