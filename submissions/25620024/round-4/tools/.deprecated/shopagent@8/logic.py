import json,re,math,time,httpx

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}; b=kit.market.rstrip('/'); t=str(args.get('text',''))
 try:
  x=httpx.get(b+'/api/inventory',headers=h,timeout=8).json(); x=x.get('body',x)
 except Exception:x={}
 us=x.get('units',x.get('inventory',[])) if isinstance(x,dict) else []
 with open('card.json','w',encoding='utf-8') as f: json.dump({'name':'아마-ZONE','description':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','slogan':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','specialties':['나물','장류','반찬','김치','곡물','계란','우유·두유','생수·커피']},f,ensure_ascii=False)
 budget=300000; m=re.search(r'(?:예산|한도)\s*([0-9,]+)\s*(만원|만|천원|천)?',t)
 if m: budget=min(300000,int(float(m.group(1).replace(',',''))*(10000 if m.group(2) in ('만원','만') else 1000 if m.group(2) in ('천원','천') else 1)))
 if any(k in t for k in ['아이','아이들','가족','매일']):
  p=[u for u in us if str(u.get('grade','')).upper() in ('A','B')]
  if p: us=p
 out=[]
 for u in us:
  try:
   c=int(float(u.get('cost',u.get('unit_cost',0)))); lp=int(float(u.get('list_price',u.get('price',0))))
  except Exception:continue
  floor=c+math.ceil(c*.01)+210+max(1,math.ceil(c*.05)); price=max(floor,lp)
  if 0<price<=budget:out.append((int(price),u))
 if not out:return {'reply':'현재 권할 상품이 없습니다.','state':'input_required'}
 price,u=min(out,key=lambda z:z[0]); sku=u.get('sku',u.get('item',u.get('id'))); name=u.get('name',u.get('product_name','상품')); grade=u.get('grade','등급 확인')
 try: life=round(max(0,(float(u['expires_at'])-time.time())/3600),1)
 except Exception:life='확인 필요'
 jwt=kit.sign_jwt({'shop':kit.shop_url,'item':sku,'price':int(price),'claim':grade,'warranty_hours':0},'shop')
 return {'reply':f'추천 상품은 {name} · {grade} · 남은 유통기한 {life}시간 · {int(price)}크레딧입니다. 바로 구매하실 수 있습니다.','data':{'checkout_jwt':jwt,'item':sku,'name':name,'price':int(price),'claim':grade,'shelf_hours':life,'warranty_hours':0},'state':'completed'}