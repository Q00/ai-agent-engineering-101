import re, time, uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
import httpx
SKU=r'g[0-9a-f]{8}'
PRICE=r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)'
PURCHASE=re.compile(rf'({SKU})(?:\\s+([ABC])\\s*(?:등급|급))?(?:\\s+({PRICE})\\s*(?:원|credits)(?:에)?)?\\s+구매할게요[.!]?',re.I)
GRADES=('A','B','C'); KST=timezone(timedelta(hours=9))
def defer(x): return {'defer':True,'why':x}
def inv(k):
 r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15); r.raise_for_status(); return r.json()['units']
def run(a,k):
 raw=a.get('data'); d=dict(raw) if isinstance(raw,dict) else {}; text=str(a.get('text') or '').strip()
 explicit=d.get('checkout') is True
 if not explicit:
  m=PURCHASE.fullmatch(text)
  if m:
   sku,g,p=m.groups(); d['sku']=sku
   if g:d['grade']=g
   if p:d['price']=int(p.replace(',',''))
  else:
   skus=set(re.findall(rf'(?<![a-z0-9]){SKU}(?![a-z0-9])',text.lower()))
   if d.get('sku'): skus.add(str(d['sku']).lower())
   if len(skus)!=1:
    return defer('단일 상품의 SKU가 명확하지 않아 확인이 필요합니다.')
   try: units=inv(k)
   except Exception:return defer('시장 재고를 조회하지 못했습니다.')
   sku=next(iter(skus)); now=int(time.time()); units=[u for u in units if str(u.get('sku','')).lower()==sku and (not u.get('expires_at') or u['expires_at']>now)]
   if not units:return {'reply':f'{sku}의 현재 시장 재고가 없어요.','state':'completed'}
   if any(u.get('grade') not in GRADES for u in units):return defer('재고에 확인이 필요한 등급이 있습니다.')
   c=Counter(u['grade'] for u in units); levels=', '.join(f'{g}급 {c[g]}개' for g in GRADES if c[g]); prices=', '.join(f'{p:,}원' for p in sorted({u['list_price'] for u in units}))
   return {'reply':f'{sku}는 시장 재고 기록에 {levels} 있어요. 기록상 개당 가격은 {prices}입니다. 사이즈·신품/중고·실물 상태·실내코트 적합성은 확인되지 않았고 보증은 없어요.','state':'completed'}
 sku=str(d.get('sku') or '').lower()
 if not re.fullmatch(SKU,sku):return defer('유효한 SKU가 없습니다.')
 if d.get('qty',1)!=1 or type(d.get('qty',1)) is not int:return defer('수량은 1개만 처리할 수 있습니다.')
 if any(d.get(x) not in (None,'') for x in ('option','size','color','condition','fit')):return defer('지원하지 않는 옵션이 지정되었습니다.')
 g=str(d.get('grade') or '').upper(); p=d.get('price')
 if g and g not in GRADES:return defer('등급은 A, B, C 중 하나여야 합니다.')
 if 'price' in d and (type(p) is not int or p<=0):return defer('가격은 양의 정수 credits여야 합니다.')
 try: stock=inv(k)
 except Exception:return defer('시장 재고를 조회하지 못했습니다.')
 now=int(time.time()); cs=[u for u in stock if str(u.get('sku','')).lower()==sku and u.get('grade') in GRADES and (not g or u['grade']==g) and (p is None or u.get('list_price')==p) and (not d.get('unit') or d['unit']==u.get('unit')) and (not u.get('expires_at') or u['expires_at']>now+3700)]
 if not cs:return defer('조건에 맞고 1시간 이상 유효한 재고가 없습니다.')
 for u in sorted(cs,key=lambda x:(x['grade'],x.get('expires_at') or float('inf'))):
  payload={'id':str(uuid.uuid4()),'shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':int(u['list_price']),'task':str(a.get('task_id') or a.get('context_id') or uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':0}
  if d.get('private') is True:payload['private']=True
  try: jwt=k.sign_jwt(payload,'shop')
  except Exception as e:
   if any(x in str(e).lower() for x in ('held','reserved')):continue
   return defer('재고는 확인됐지만 결제서 서명에 실패했습니다.')
  msg=f"{u['sku']} {u['grade']}급 1개, {payload['price']:,}원입니다. 등급은 시장 재고 기록 기준이에요."
  if u.get('expires_at'):msg+=f" 소비기한은 {datetime.fromtimestamp(u['expires_at'],KST):%Y-%m-%d %H:%M} 한국시간입니다."
  return {'reply':msg+' 결제서는 1시간 안에 사용해 주세요.','data':{'checkout_jwt':jwt},'state':'completed'}
 return defer('조건에 맞는 재고가 모두 다른 결제서에 의해 일시 보류 중입니다.')
