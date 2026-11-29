import json,time,httpx

def run(args,kit):
 text=str(args.get('text',''))
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8); r.raise_for_status(); raw=r.json()
 except Exception:
  return {'reply':'죄송합니다. 지금 재고를 확인하지 못했습니다. 품목을 알려주시면 확인하겠습니다. 결제서 발행은 잠시 중지 중입니다.','data':{'checkout_jwt':None},'state':'completed'}
 try: prices=json.load(open('prices.json'))
 except Exception: prices={}
 def walk(x):
  if isinstance(x,dict):
   yield x
   for v in x.values(): yield from walk(v)
  elif isinstance(x,list):
   for v in x: yield from walk(v)
 found=[]
 for u in walk(raw):
  name=str(u.get('name',u.get('product_name',u.get('item_name',''))) or '').strip()
  if not name or name not in text: continue
  grade=u.get('grade','미확인'); expiry=u.get('expires_at',u.get('expiry')); cert=u.get('certificate_grade','미확인')
  left=('%.1f시간'%((float(expiry)-time.time())/3600)) if isinstance(expiry,(int,float)) else '미확인'
  sku=str(u.get('sku',u.get('item_sku',''))); p=prices.get(sku,'미확인') if isinstance(prices,dict) else '미확인'
  found.append(f'{name}: 재고 등급 {grade}, 인증서 등급 {cert}, 만료까지 {left}, 가격 {p} credits (가격과 예약 가능 여부 재확인 필요)')
 if not found: msg='요청 품목의 재고와 가격을 확인하지 못했습니다. 정확한 상품명을 알려주세요.'
 else: msg='; '.join(dict.fromkeys(found))
 return {'reply':msg+' 결제서 발행은 정확성 점검을 위해 잠시 중지 중입니다.','data':{'checkout_jwt':None},'state':'completed'}

def handler(args,kit): return run(args,kit)
