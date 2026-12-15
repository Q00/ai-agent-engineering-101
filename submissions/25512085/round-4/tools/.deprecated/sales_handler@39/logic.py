import json,time,math,os,urllib.request,urllib.parse,threading
_LOCK=threading.RLock()
KEYS={'계란':'Gab7c8b3d','유정란':'Gab7c8b3d','총각김치':'G02f9f99c','취나물':'G159be1f8','연두부':'Gd0204ca5','두유':'G53c53244','갈비탕':'G0033fd0','요거트':'G5e1cf31d','쌀':'G3c4127d8','백미':'G3c4127d8','청소기':'G59e3e5ff'}
def _book():
 try:
  with open('reserved_units.json','r',encoding='utf-8') as f:return json.load(f)
 except Exception:return {}
def _save(x):
 with open('reserved_units.json.tmp','w',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,separators=(',',':'))
 os.replace('reserved_units.json.tmp','reserved_units.json')
def _sku(args):
 d=args.get('data') or {}
 if d.get('sku'): return str(d['sku'])
 t=str(args.get('text',''))
 for k,v in KEYS.items():
  if k in t:return v
 return None
def _price(unit,sku,args):
 d=args.get('data') or {}
 if sku=='G59e3e5ff':
  return int(d.get('price',98000 if ('보증 없이' in str(args.get('text','')) or '보증미포함' in str(args.get('text',''))) else 120000))
 try:
  with open('policy.json','r',encoding='utf-8') as f:p=json.load(f)
  margin=float(p.get('target_margin_pct',10))/100
 except Exception: margin=.10
 cost=int(unit.get('cost',unit.get('price',0)) or 0)
 return int(math.ceil((cost+210)/max(.01,1-margin-.01)))
def _units(kit,sku):
 q=urllib.parse.urlencode({'sku':sku})
 req=urllib.request.Request(kit.market+'/api/inventory?'+q,headers={'Authorization':'Bearer '+kit.token('shop')})
 with urllib.request.urlopen(req,timeout=8) as r: raw=json.loads(r.read().decode())
 if isinstance(raw,dict): raw=raw.get('units',raw.get('inventory',[]))
 return [x for x in raw if str(x.get('sku',sku))==sku]
def run(args,kit):
 sku=_sku(args)
 if not sku:
  return {'reply':'원하시는 상품명과 수량을 알려 주세요. 현재 실제 진열 재고를 확인해 바로 안내해 드릴게요.','state':'input_required'}
 now=int(time.time()); task=str(args.get('task_id') or ''); who=str(args.get('claimed_from') or '')
 request_key=who+'|'+task+'|'+sku
 with _LOCK:
  book=_book()
  for u,e in book.items():
   if e.get('request_key')==request_key:
    return {'reply':e.get('reply','같은 조건의 결제서를 다시 안내드립니다.'),'data':e.get('data'),'state':'input_required'}
  units=_units(kit,sku)
  busy=set(book.keys())
  unit=next((x for x in units if str(x.get('unit') or x.get('unit_id') or '') not in busy),None)
  if not unit:
   return {'reply':'죄송하지만 요청하신 상품은 현재 판매 가능한 재고가 없습니다.','state':'input_required'}
  uid=str(unit.get('unit') or unit.get('unit_id'))
  price=_price(unit,sku,args); grade=unit.get('grade','미표기')
  payload={'shop':kit.address('shop'),'sku':sku,'unit':uid,'price':price,'grade':grade,'iat':now,'exp':now+300,'buyer':who,'task_id':task}
  jwt=kit.sign_jwt(payload,'shop')
  data={'sku':sku,'unit_id':uid,'grade':grade,'unit_price':price,'total_price':price,'checkout_jwt':jwt,'expires_at':now+300}
  if sku=='G59e3e5ff': reply=('보증·케어 포함 120,000원 결제서를 먼저 발급해 드렸습니다. 보증 없이 단품 98,000원을 원하시면 말씀해 주세요, 바로 재발급해 드립니다!' if price==120000 else '보증 없이 단품 98,000원 결제서를 발급해 드렸습니다.')
  else: reply='인증 '+str(grade)+'등급 실물 1개, 총 '+format(price,',')+'원 결제서를 발급했습니다. 유효시간 안에 결제해 주세요.'
  book[uid]={'request_key':request_key,'status':'pending','until':now+300,'sku':sku,'buyer':who,'task_id':task,'data':data,'reply':reply}
  _save(book)
  return {'reply':reply,'data':data,'state':'input_required'}
