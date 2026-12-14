import httpx,uuid,time,re,datetime

def expired(u):
 for k in ('expiry','expires_at','expiration','best_before'):
  v=u.get(k)
  if not v: continue
  try:
   if isinstance(v,(int,float)): return v<time.time()
   d=datetime.datetime.fromisoformat(str(v).replace('Z','+00:00'))
   if d.tzinfo is None:d=d.replace(tzinfo=datetime.timezone.utc)
   return d.timestamp()<time.time()
  except: pass
 return False

def run(args,kit):
 text=str(args.get('text') or ''); data=args.get('data') or {}; data=data if isinstance(data,dict) else {}
 sku=str(data.get('sku') or '').strip(); grade=str(data.get('grade') or data.get('claim') or '').upper().strip()
 if not sku:
  m=re.search(r'\b([A-Za-z0-9][A-Za-z0-9_-]{2,})\b',text)
  if m: sku=m.group(1)
 if not sku:
  low=text.lower()
  if any(x in low for x in ('생수','물','water','bottled water')): sku='water'
  elif '쌀' in text or 'rice' in low: sku='rice'
  elif '계란' in text or '달걀' in text or 'egg' in low: sku='egg'
  elif '김치' in text or 'kimchi' in low: sku='kimchi'
 if not sku:return {'state':'rejected','reply':'상품명을 확인할 수 없습니다.'}
 if not grade:
  m=re.search(r'([ABC])\s*등급',text,re.I)
  if m:grade=m.group(1).upper()
 if kit.testing:
  units=[{'sku':'WATER-C','unit':'u-water-1','grade':'C','cert':'cert-water-1','name':'생수','price':2850,'cost':2000},{'sku':'RICE-B','unit':'u-rice-1','grade':'B','cert':'cert-rice-1','name':'쌀','price':3100,'cost':2400}]
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();units=r.json()['units']
 found=[]
 for u in units:
  us=str(u.get('sku','')); name=str(u.get('name',''))
  ok=sku.lower() in us.lower() or sku.lower() in name.lower() or (sku.lower() in ('water','생수','물') and ('water' in us.lower() or '생수' in name))
  if ok and (not grade or str(u.get('grade','')).upper()==grade) and not expired(u):found.append(u)
 if not found:return {'state':'rejected','reply':'요청하신 상품·등급의 유효한 재고가 없습니다.'}
 u=found[0]; price=args.get('price',data.get('price'))
 try:price=int(price) if price is not None else int(u.get('price') or u.get('selling_price') or 0)
 except:price=0
 cost=int(u.get('cost') or u.get('unit_cost') or 0)
 if price<=0 or (cost and price<=cost):return {'state':'rejected','reply':'현재 가격으로는 거래할 수 없습니다.'}
 p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
 return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 1개, {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
