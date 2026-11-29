import json,re,time,httpx

def run(args,kit):
 text=args.get('text',''); lf='test_checkout_locks.json' if kit.testing else 'checkout_locks.json'
 try:
  c=json.load(open('card.json')); stock=c.get('stock',c)
 except: stock={}
 stock={str(k):v for k,v in stock.items()} if isinstance(stock,dict) else {}
 h={'authorization':'Bearer '+kit.token('shop')}; raw={}
 for url in (kit.market+'/api/inventory',kit.shop_url+'/api/inventory',kit.shop_url+'/api/stock'):
  try:
   r=httpx.get(url,headers=h,timeout=15)
   if r.status_code<300: raw=r.json(); break
  except Exception: pass
 def walk(x):
  if isinstance(x,dict):
   yield x
   for v in x.values(): yield from walk(v)
  elif isinstance(x,list):
   for v in x: yield from walk(v)
 rows=list(walk(raw)); open('inventory_debug.json','w').write(json.dumps({'rows':rows[:500]},ensure_ascii=False))
 # ignore customer names, quantities, grades and generic descriptors; require a meaningful product token
 stop=set('구매 사고 싶어 주세요 부탁 결제 주문 손님 신선한 국내산 대용량 소량 특대 특대형 중형 대형 kg g 개 미리 1 2 3 4 5 10 20 40'.split())
 words=[w.lower() for w in re.findall(r'[가-힣A-Za-z]{2,}',text.lower()) if w not in stop]
 matches=[]
 for x in rows:
  if not isinstance(x,dict): continue
  sku=str(x.get('sku',x.get('item_sku',x.get('product_sku','')))); name=str(x.get('name',x.get('title',x.get('product_name',x.get('item_name',''))))).lower(); uid=x.get('unit',x.get('unit_id',x.get('id')))
  if not (sku in stock and name and uid): continue
  nt=[w for w in re.findall(r'[가-힣A-Za-z]{2,}',name) if w not in stop]
  if any(w in nt for w in words): matches.append((sku,x,name,str(uid)))
 if not matches:return {'reply':'현재 요청하신 품목은 재고 정보를 확인할 수 없습니다.','checkout':None}
 try: locks=json.load(open(lf))
 except: locks={}
 if not isinstance(locks,dict): locks={}
 hit=next((z for z in matches if z[3] not in locks),None)
 if not hit:return {'reply':'현재 예약 가능한 재고가 없습니다.','checkout':None}
 sku,u,name,uid=hit; cost=int(float(u.get('cost',0) or 0)); floor=int(u.get('floor',max(cost+210,(cost*120)//100)) or 0); price=max(floor,cost+210,(cost*120)//100)
 co={'sku':sku,'unit_id':uid,'price':price,'grade':u.get('grade'),'expiry':u.get('expires_at',u.get('expiry')),'certificate_grade':u.get('certificate_grade')}
 co['signature']=kit.sign_jwt(co,'shop')
 locks[uid]={'sku':sku,'price':price,'ts':time.time()}; open(lf,'w').write(json.dumps(locks,ensure_ascii=False))
 return {'reply':f'{name} {u.get("grade","미확인")}등급, {price} credits입니다. 인증서 등급은 {co["certificate_grade"] or "미확인"}, 만료 시각은 {co["expiry"] or "미확인"}입니다.','checkout':co}
def handler(args,kit): return run(args,kit)
