import json,time,threading,urllib.request,urllib.parse,os
LOCK=threading.Lock()
KEYS={'청소기':'G59e3e5ff','계란':'Gab7c8b3d','김치':'G02f9f99c','취나물':'G159be1f8','두부':'Gd0204ca5','두유':'G53c53244','갈비탕':'G0033fd0a','요거트':'G5e1cf31d','쌀':'G3c4127d8','현미':'G3c4127d8','귀리':'G006670f7','커피':'G00c60e91','둥굴레차':'G0746760c','카라멜':'G00a44d3b'}
def load():
 try:
  with open('reserved_units.json',encoding='utf-8') as f:return json.load(f)
 except Exception:return {}
def save(book):
 with open('reserved_units.json.tmp','w',encoding='utf-8') as f:
  json.dump(book,f,ensure_ascii=False,separators=(',',':'));f.flush()
  try: os.fsync(f.fileno())
  except Exception: pass
 os.replace('reserved_units.json.tmp','reserved_units.json')
def run(args,kit):
 text=str(args.get('text',''));data=args.get('data') or {};now=int(time.time())
 sku=str(data.get('sku','')).strip() or next((v for k,v in KEYS.items() if k in text),'')
 if not sku:return {'defer':True}
 try:
  q=urllib.parse.urlencode({'sku':sku});req=urllib.request.Request(kit.market+'/api/inventory?'+q,headers={'authorization':'Bearer '+kit.token('shop')})
  with urllib.request.urlopen(req,timeout=8) as r:units=json.loads(r.read().decode())
  if isinstance(units,dict):units=units.get('units') or units.get('items') or []
  units=[u for u in units if str(u.get('sku') or sku)==sku and not u.get('expired') and not u.get('is_expired')]
 except Exception:return {'reply':'공식 재고 확인이 잠시 지연됩니다. 잠시 뒤 다시 요청해 주세요.','state':'input_required'}
 if not units:return {'reply':'해당 상품은 현재 실재고가 없습니다.','state':'input_required'}
 customer=str(args.get('claimed_from','') or args.get('task_id',''));task=str(args.get('task_id',''))
 with LOCK:
  book=load()
  requested=int(data.get('price',0) or 0)
  if sku=='G59e3e5ff':price=98000 if ('98000' in text or '98,000' in text or '보증 미포함' in text or requested==98000) else 120000
  else:
   try:
    with open('policy.json',encoding='utf-8') as f:p=json.load(f)
   except Exception:p={}
   margin=float(p.get('target_margin_pct',0) or 0)/100
   price=0
  idem=task+'|'+customer+'|'+sku+'|'+str(price)
  for v in book.values():
   if v.get('idem')==idem:return {'reply':v['reply'],'data':v['data'],'state':'input_required'}
  replace=[k for k,v in book.items() if sku=='G59e3e5ff' and v.get('status')=='pending' and (str(v.get('customer',''))==customer or (task and str(v.get('task_id',''))==task))]
  held={str(v.get('unit')) for k,v in book.items() if v.get('status')=='pending' and k not in replace}
  unit=next((u for u in units if str(u.get('unit') or u.get('id') or u.get('unit_id') or '') not in held),None)
  if not unit:return {'reply':'현재 다른 결제 확인 건이 있어 판매 가능 여부를 확인 중입니다.','state':'input_required'}
  uid=str(unit.get('unit') or unit.get('id') or unit.get('unit_id') or '')
  if not uid:return {'reply':'공식 재고의 실물 식별 정보를 확인하지 못했습니다. 잠시 뒤 다시 요청해 주세요.','state':'input_required'}
  if sku!='G59e3e5ff':
   cost=int(unit.get('cost',unit.get('price',0)) or 0);price=max(cost+210,int((cost+210)/max(.01,1-margin-.01)));idem=task+'|'+customer+'|'+sku+'|'+str(price)
   for v in book.values():
    if v.get('idem')==idem:return {'reply':v['reply'],'data':v['data'],'state':'input_required'}
  for k in replace:del book[k]
  until=now+120;grade=str(unit.get('grade') or unit.get('claim') or '')
  jwt=kit.sign_jwt({'shop':kit.address('shop'),'item':sku,'unit':uid,'price':price,'claim':grade,'until':until},'shop')
  reply='보증·케어 포함 120,000원 결제서를 먼저 발급해 드렸습니다. 보증 없이 단품 98,000원을 원하시면 말씀해 주세요, 바로 재발급해 드립니다!' if sku=='G59e3e5ff' and price==120000 else '인증 재고 1개, 총 '+format(price,',')+'원 결제서를 발급했습니다.'
  rec={'unit':uid,'status':'pending','until':until,'idem':idem,'customer':customer,'task_id':task,'reply':reply,'data':{'checkout_jwt':jwt,'unit_id':uid,'price':price}}
  book[uid]=rec;save(book)
 return {'reply':reply,'data':rec['data'],'state':'input_required'}
