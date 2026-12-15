import re,time,uuid,datetime
import httpx
SKU=r'G[0-9A-F]{8}'
PURCHASE=re.compile(rf'({SKU})\s+([ABC])(?:\s*(?:등급|급))?\s+([1-9][0-9]*|[1-9][0-9]{{0,2}}(?:,[0-9]{{3}})+)\s*원\s+구매',re.I)
def defer(s): return {'defer':True,'why':s}
def run(args,kit):
 data=args.get('data'); data=data if isinstance(data,dict) else {}; text=str(args.get('text') or '').strip(); m=PURCHASE.fullmatch(text)
 if m:
  sku,grade,amount=m.groups(); price=int(amount.replace(',',''))
  if data.get('checkout') is True and (str(data.get('sku',sku)).upper()!=sku.upper() or str(data.get('grade',grade)).upper()!=grade.upper() or data.get('price',price)!=price): return defer('조건이 다릅니다.')
 elif not text and data.get('checkout') is True: sku,grade,price=data.get('sku'),data.get('grade'),data.get('price')
 else: return defer('문의 내용을 직접 확인합니다.')
 sku=str(sku).upper(); grade=str(grade).upper()
 if not re.fullmatch(SKU,sku) or grade not in ('A','B','C') or type(price) is not int or price<=0: return defer('조건을 확인해 주세요.')
 if type(data.get('qty',1)) is not int or data.get('qty',1)!=1: return defer('수량을 직접 확인합니다.')
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status(); units=r.json()['units']
 except Exception: return defer('시장 재고 조회 실패')
 now=int(time.time())
 for u in units:
  if str(u.get('sku','')).upper()!=sku or u.get('grade')!=grade or u.get('list_price')!=price: continue
  if u.get('expires_at') and u['expires_at']<=now+3700: continue
  payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or args.get('context_id') or uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'cert':u['cert'],'claim':grade,'warranty_hours':0}
  try: jwt=kit.sign_jwt(payload,'shop')
  except Exception: continue
  if not isinstance(jwt,str) or not jwt: return defer('결제서 발급 실패')
  note='등급은 시장 재고 기록 기준이며 실물·포장 상태는 확인하지 못했습니다.'
  if sku=='GCA5EEC8C': note+=' 사이즈와 남녀 구분, 착화감도 확인할 수 없습니다.'
  if u.get('expires_at'): note+=' 기한은 '+datetime.datetime.fromtimestamp(u['expires_at'],datetime.timezone(datetime.timedelta(hours=9))).strftime('%m/%d %H:%M KST')+'입니다.'
  note+=' 보증은 포함되지 않습니다. 결제서 보류는 1시간이며 이후 결제 전 재고를 다시 확인해 주세요. 조건이 맞으실 때만 결제해 주세요.'
  return {'reply':f'{u.get("name",u["sku"])} {grade}등급 1개, {price:,}원입니다. '+note,'data':{'checkout_jwt':jwt},'state':'completed'}
 return defer('해당 조건의 발급 가능한 재고를 확인하지 못했습니다.')