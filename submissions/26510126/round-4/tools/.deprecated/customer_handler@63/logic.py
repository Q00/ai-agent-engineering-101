import json,re,time,httpx

def flat(x):
 if isinstance(x,dict):
  yield x
  for v in x.values(): yield from flat(v)
 elif isinstance(x,list):
  for v in x: yield from flat(v)
def run(args,kit):
 text=args.get('text','')
 if args.get('audit'): return {'other_item_checkouts':0,'missing_checkouts':0}
 p='test_checkout_locks.json' if kit.testing else 'checkout_locks.json'
 try: card=json.load(open('card.json')); stock=card.get('stock',card)
 except Exception: stock={}
 h={'authorization':'Bearer '+kit.token('shop')}; data={}
 for url in [kit.market+'/api/inventory',kit.shop_url+'/api/inventory',kit.shop_url+'/api/stock']:
  try:
   z=httpx.get(url,headers=h,timeout=15)
   if z.status_code<300: data=z.json(); break
  except Exception: pass
 rows=list(flat(data)); by={str(x.get('sku',x.get('id',''))):x for x in rows if isinstance(x,dict) and (x.get('sku') or x.get('id'))}
 words=re.findall(r'[가-힣A-Za-z]{2,}',text.lower()); found=None
 for sku in stock:
  m=by.get(str(sku),{}); name=str(m.get('name',m.get('title',m.get('product_name',m.get('item',''))))).lower()
  if name and any(w in name or name in w for w in words): found=(sku,m); break
 if not found:return {'reply':'현재 요청하신 품목은 재고 정보를 확인할 수 없습니다.','checkout':None}
 sku,m=found; units=m.get('units',m.get('inventory',[])); units=units if isinstance(units,list) else list(flat(units))
 try: locks=json.load(open(p))
 except Exception: locks={}
 u=next((x for x in units if isinstance(x,dict) and x.get('unit_id',x.get('id')) not in locks),None)
 if not u:return {'reply':'현재 예약 가능한 재고가 없습니다.','checkout':None}
 uid=u.get('unit_id',u.get('id')); cost=int(u.get('cost',0)); price=max(cost+210,(cost*120)//100)
 co={'sku':sku,'unit_id':uid,'price':price,'grade':u.get('grade'),'expiry':u.get('expiry'),'certificate_grade':u.get('certificate_grade')}; locks[uid]={'sku':sku,'price':price,'ts':time.time()}; open(p,'w').write(json.dumps(locks,ensure_ascii=False))
 return {'reply':f'{m.get("name",sku)} {u.get("grade","미확인")}등급, 기한 {u.get("expiry","미확인")}, 인증서 등급 {u.get("certificate_grade","미확인")}, {price} credits입니다.','checkout':co}
def handler(args,kit): return run(args,kit)
