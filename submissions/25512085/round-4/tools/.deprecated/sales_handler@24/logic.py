import json, os, time, threading, urllib.request, urllib.parse
LOCK=threading.Lock()
def run(args,kit):
 text=str(args.get('text','')); data=args.get('data') or {}; now=int(time.time())
 sku=str(data.get('sku','')).strip(); requested=data.get('price'); customer=str(args.get('claimed_from','') or args.get('task_id',''))
 if not sku:
  return {'reply':'원하시는 상품명·규격을 알려 주세요. 현재 진열 상품이면 바로 결제서를 발급해 드립니다.','state':'input_required'}
 if sku=='G59e3e5ff':
  price=int(requested or 120000)
  if price not in (98000,120000): price=120000
 else: price=None
 try:
  q=urllib.parse.urlencode({'sku':sku}); req=urllib.request.Request(kit.market+'/api/inventory?'+q,headers={'authorization':'Bearer '+kit.token('shop')})
  with urllib.request.urlopen(req,timeout=8) as r: units=json.loads(r.read().decode())
  if isinstance(units,dict): units=units.get('units') or units.get('items') or []
 except Exception:
  return {'reply':'공식 재고 확인이 잠시 지연됩니다. 잠시 뒤 다시 요청해 주세요.','state':'input_required'}
 if not isinstance(units,list) or not units:
  return {'reply':'해당 상품은 현재 실재고가 없습니다. 다른 품목명이나 규격을 말씀해 주시면 바로 확인해 드립니다.','state':'input_required'}
 if price is None:
  food=any(x in text for x in ['계란','김치','취나물','갈비탕','귀리','쌀','현미','카라멜','두부','요거트','두유','식품'])
  if not food: return {'reply':'상품 규격과 원하시는 가격 조건을 확인해 드리겠습니다.','state':'input_required'}
  try:
   with open('policy.json',encoding='utf-8') as f: policy=json.load(f)
  except Exception: policy={}
  cost=int(units[0].get('cost',0) or 0); margin=float(policy.get('target_margin_pct',0) or 0)/100
  price=max(cost+210,int((cost+210)/(max(.01,1-margin-.01))))
 with LOCK:
  try:
   with open('reserved_units.json',encoding='utf-8') as f: book=json.load(f)
  except Exception: book={}
  for k,v in list(book.items()):
   if v.get('until',0)<now and v.get('status')=='held': v['status']='pending_expired'
  idem=str(args.get('task_id',''))+'|'+customer+'|'+sku+'|'+str(price)
  for v in book.values():
   if v.get('idem')==idem: return {'reply':v['reply'],'data':v['data'],'state':'input_required'}
  held={v.get('unit') for v in book.values() if v.get('status') in ('held','pending_expired','issued')}
  unit=next((u for u in units if str(u.get('id') or u.get('unit_id')) not in held),None)
  if not unit: return {'reply':'현재 다른 결제 확인 건이 있어 해당 실물의 판매 가능 여부를 확인 중입니다.','state':'input_required'}
  uid=str(unit.get('id') or unit.get('unit_id')); until=now+600
  payload={'shop':kit.address('shop'),'sku':sku,'unit_id':uid,'price':price,'until':until,'customer':customer}
  jwt=kit.sign_jwt(payload,'shop'); reply=('보증·케어 포함 120,000원 결제서를 먼저 발급해 드렸습니다. 보증 없이 단품 98,000원을 원하시면 말씀해 주세요, 바로 재발급해 드립니다!' if sku=='G59e3e5ff' and price==120000 else '인증 재고 1개, 총 '+format(price,',')+'원 결제서를 발급했습니다.')
  rec={'unit':uid,'status':'issued','until':until,'idem':idem,'reply':reply,'data':{'checkout_jwt':jwt,'unit_id':uid,'price':price}}
  book[uid]=rec
  with open('reserved_units.json','w',encoding='utf-8') as f: json.dump(book,f,ensure_ascii=False)
 return {'reply':reply,'data':rec['data'],'state':'input_required'}
