import json,re,math,time,statistics,httpx

def get_json(url,headers):
 try:
  r=httpx.get(url,headers=headers,timeout=8)
  return r.json()
 except Exception:return {}

def flat(x):
 if isinstance(x,dict):
  for k in ('body','units','inventory','items','records','ledger','settles','transactions'):
   if k in x:
    v=x[k]
    if isinstance(v,list): return v
    if isinstance(v,dict): return flat(v)
  return [x]
 return x if isinstance(x,list) else []

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}; b=kit.market.rstrip('/'); t=str(args.get('text',''))
 inv=flat(get_json(b+'/api/inventory',h))
 with open('card.json','w',encoding='utf-8') as f:
  json.dump({'name':'아마-ZONE','description':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','slogan':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','specialties':['나물','장류','반찬','김치','곡물','계란','우유·두유','생수·커피','원예·청소·정리용품']},f,ensure_ascii=False)
 budget=300000
 m=re.search(r'(?:예산|한도)\s*([0-9,]+)\s*(만원|만|천원|천)?',t)
 if m: budget=min(300000,int(float(m.group(1).replace(',',''))*(10000 if m.group(2) in ('만원','만') else 1000 if m.group(2) in ('천원','천') else 1)))
 # meaningful requested terms, while ignoring generic shopping words
 stop={'추천','상품','가격','얼마','주세요','사고','싶어요','구매','예산','한도','있는','있나요','팔아요','파나요','좀','요','원'}
 terms=[z for z in re.findall(r'[가-힣A-Za-z0-9·]+',t) if z not in stop and not z.isdigit() and len(z)>=2]
 def label(u): return ' '.join(str(u.get(k,'')) for k in ('name','product_name','item','category','sku'))
 matches=[u for u in inv if any(q in label(u) for q in terms)] if terms else []
 pool=matches or inv
 # recent settle amounts by SKU; tolerate several ledger shapes
 led=flat(get_json(b+'/api/ledger',h)); med={}
 vals={}
 for r in led:
  if not isinstance(r,dict): continue
  typ=str(r.get('type',r.get('event',r.get('action','')))).lower()
  if typ and 'settle' not in typ and r.get('kind','').lower()!='settle': continue
  sku=r.get('sku',r.get('item',r.get('product_sku'))); amt=r.get('amount',r.get('price',r.get('total')))
  try:
   if sku is not None: vals.setdefault(str(sku),[]).append(float(amt))
  except Exception: pass
 for k,v in vals.items(): med[k]=statistics.median(v)
 out=[]
 for u in pool:
  try:
   cost=int(float(u.get('cost',u.get('unit_cost',0)))); lp=int(float(u.get('list_price',u.get('price',0))))
  except Exception: continue
  floor=cost+math.ceil(cost*.01)+210+max(1,math.ceil(cost*.05))
  sku=str(u.get('sku',u.get('item',u.get('id',''))))
  target=med.get(sku,lp*.65)
  price=max(floor,math.floor(target))
  if 0<price<=budget: out.append((price,u))
 if not out:
  if matches:return {'reply':'요청하신 상품은 현재 가격·유통기한·등급 조건으로 권하기 어렵습니다. 다른 상품을 찾아드릴까요?','state':'input_required'}
  return {'reply':'요청하신 상품을 찾지 못했고, 현재 권할 상품도 없습니다.','state':'input_required'}
 price,u=min(out,key=lambda z:(0 if u in matches else 1,z[0])) if matches else min(out,key=lambda z:z[0])
 sku=u.get('sku',u.get('item',u.get('id'))); name=u.get('name',u.get('product_name','상품')); grade=u.get('grade','등급 확인')
 try: life=round(max(0,(float(u['expires_at'])-time.time())/3600),1)
 except Exception: life='확인 필요'
 jwt=kit.sign_jwt({'shop':kit.shop_url,'item':sku,'price':int(price),'claim':grade,'warranty_hours':0},'shop')
 prefix='' if matches or not terms else '말씀하신 상품은 재고에 없어 '
 return {'reply':f'{prefix}추천 상품은 {name} · {grade} · 남은 유통기한 {life}시간 · {int(price)}크레딧입니다. 바로 구매하실 수 있습니다.','data':{'checkout_jwt':jwt,'item':sku,'name':name,'price':int(price),'claim':grade,'shelf_hours':life,'warranty_hours':0},'state':'completed'}