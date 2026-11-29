import json,re,time,httpx
def run(args,kit):
 text=args.get('text',''); p='test_checkout_locks.json' if kit.testing else 'checkout_locks.json'
 try: c=json.load(open('card.json')); stock=c.get('stock',c)
 except: stock={}
 h={'authorization':'Bearer '+kit.token('shop')}; raw={}
 for u in [kit.market+'/api/inventory',kit.shop_url+'/api/inventory',kit.shop_url+'/api/stock']:
  try:
   r=httpx.get(u,headers=h,timeout=15)
   if r.status_code<300: raw=r.json(); break
  except: pass
 def rec(x):
  if isinstance(x,dict):
   yield x
   for v in x.values(): yield from rec(v)
  elif isinstance(x,list):
   for v in x: yield from rec(v)
 rows=list(rec(raw)); words=re.findall(r'[가-힣A-Za-z]{2,}',text.lower())
 open('inventory_debug.json','w').write(json.dumps({'rows':rows[:300],'words':words},ensure_ascii=False))
 found=None
 for x in rows:
  s=str(x.get('sku',x.get('id',''))); name=str(x.get('name',x.get('title',x.get('product_name',x.get('item',x.get('product','')))))).lower()
  if s in stock and name and any(w in name or name in w for w in words): found=(s,x); break
 if not found:return {'reply':'현재 요청하신 품목은 재고 정보를 확인할 수 없습니다.','checkout':None}
 sku,m=found; us=m.get('units',m.get('inventory',[])); us=us if isinstance(us,list) else list(rec(us))
 try: locks=json.load(open(p))
 except: locks={}
 u=next((z for z in us if isinstance(z,dict) and z.get('unit_id',z.get('id')) not in locks),None)
 if not u:return {'reply':'현재 예약 가능한 재고가 없습니다.','checkout':None}
 uid=u.get('unit_id',u.get('id')); cost=int(u.get('cost',0)); price=max(cost+210,(cost*120)//100); co={'sku':sku,'unit_id':uid,'price':price,'grade':u.get('grade'),'expiry':u.get('expiry'),'certificate_grade':u.get('certificate_grade')}
 locks[uid]={'sku':sku,'price':price,'ts':time.time()}; open(p,'w').write(json.dumps(locks,ensure_ascii=False)); return {'reply':f'{name} {u.get("grade","미확인")}등급, {price} credits입니다.','checkout':co}
def handler(args,kit): return run(args,kit)
