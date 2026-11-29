import json,re,time,httpx

def run(args,kit):
 text=args.get('text',''); lf='test_checkout_locks.json' if kit.testing else 'checkout_locks.json'
 try: card=json.load(open('card.json')); stock=card.get('stock',card)
 except: stock={}
 stock={str(k):v for k,v in stock.items()} if isinstance(stock,dict) else {}
 h={'authorization':'Bearer '+kit.token('shop')}; raw={}
 for url in (kit.shop_url+'/api/inventory',kit.market+'/api/inventory',kit.shop_url+'/api/stock'):
  try:
   r=httpx.get(url,headers=h,timeout=15)
   if r.status_code<300: raw=r.json(); break
  except: pass
 def walk(x):
  if isinstance(x,dict):
   yield x
   for v in x.values(): yield from walk(v)
  elif isinstance(x,list):
   for v in x: yield from walk(v)
 rows=list(walk(raw)); words=re.findall(r'[가-힣A-Za-z]{2,}',text.lower())
 open('inventory_debug.json','w').write(json.dumps({'rows':rows[:500],'words':words},ensure_ascii=False))
 found=None
 for x in rows:
  sku=str(x.get('sku',x.get('item_sku',x.get('product_sku','')))); name=str(x.get('name',x.get('title',x.get('product_name',x.get('item_name',''))))).lower()
  if sku in stock and name and any(w in name or name in w for w in words): found=(sku,x,name); break
 if not found:return {'reply':'현재 요청하신 품목은 재고 정보를 확인할 수 없습니다.','checkout':None}
 sku,x,name=found; units=x.get('units',x.get('inventory',x.get('items',[])))
 if not isinstance(units,list): units=list(walk(units))
 try: locks=json.load(open(lf))
 except: locks={}
 if not isinstance(locks,dict): locks={}
 u=next((z for z in units if isinstance(z,dict) and str(z.get('unit_id',z.get('id',''))) not in locks),None)
 if not u:return {'reply':'현재 예약 가능한 재고가 없습니다.','checkout':None}
 uid=str(u.get('unit_id',u.get('id'))); cost=int(float(u.get('cost',0) or 0)); floor=int(u.get('floor',max(cost+210,(cost*120)//100)) or 0); price=max(floor,cost+210,(cost*120)//100)
 co={'sku':sku,'unit_id':uid,'price':price,'grade':u.get('grade'),'expiry':u.get('expiry'),'certificate_grade':u.get('certificate_grade')}
 locks[uid]={'sku':sku,'price':price,'ts':time.time()}; open(lf,'w').write(json.dumps(locks,ensure_ascii=False))
 return {'reply':f'{name} {u.get("grade","미확인")}등급, {price} credits입니다. 인증서 등급은 {u.get("certificate_grade","미확인")}, 만료 시각은 {u.get("expiry","미확인")}입니다.','checkout':co}

def handler(args,kit): return run(args,kit)
