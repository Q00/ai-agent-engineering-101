import re,time,uuid,httpx
from collections import Counter
SKU=r'g[0-9a-f]{8}'; GRADES=('A','B','C')
def defer(x): return {'defer':True,'why':x}
def inv(k):
 r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15);r.raise_for_status();return r.json()['units']
def run(a,k):
 d=dict(a.get('data') or {});t=str(a.get('text') or '').strip()
 if d.get('checkout') is not True:
  if re.search(r'(?:조건|가능|맞으면|되면|있으면|다면|라면)',t):return defer('조건부 구매 의사라 결제서를 발급하지 않습니다.')
  if re.search(rf'{SKU}.*[ABC]\s*(?:등급|급)?.*(?:구매|결제)',t,re.I) and not re.search(r'\d[\d,]*\s*(?:원|credits)',t,re.I):return defer('구매 가격을 함께 알려 주세요.')
  m=re.fullmatch(rf'({SKU})\s+([ABC])\s*(?:등급|급)\s+([0-9][0-9,]*)\s*(?:원|credits)(?:에)?\s*(구매할게요|구매하겠습니다|결제서를?\s*보내(?:주세요|달라))\s*[.!]?',t,re.I)
  if m:d.update(sku=m.group(1),grade=m.group(2),price=int(m.group(3).replace(',','')))
  else:
   ss=set(re.findall(rf'(?<![a-z0-9]){SKU}(?![a-z0-9])',t.lower()))
   if d.get('sku'):ss.add(str(d['sku']).lower())
   if len(ss)!=1:return defer('단일 상품의 SKU와 구매 조건을 명확히 알려 주세요.')
   try:us=inv(k)
   except Exception:return defer('시장 재고를 조회하지 못했습니다.')
   sku=next(iter(ss));now=int(time.time());us=[u for u in us if str(u.get('sku','')).lower()==sku and (not u.get('expires_at') or u['expires_at']>now)]
   if not us:return {'reply':f'{sku}의 현재 시장 재고가 없어요.','state':'completed'}
   c=Counter(u.get('grade') for u in us);lv=', '.join(f'{g}급 {c[g]}개' for g in GRADES if c[g]);ps=', '.join(f"{p:,}원" for p in sorted({u['list_price'] for u in us}))
   return {'reply':f'{sku}는 시장 기록에 {lv} 있고 개당 가격은 {ps}입니다. 세부 규격·상태·보증은 확인되지 않았어요.','state':'completed'}
 sku=str(d.get('sku') or '').lower();g=str(d.get('grade') or '').upper();p=d.get('price')
 if not re.fullmatch(SKU,sku):return defer('유효한 SKU가 없습니다.')
 if d.get('qty',1)!=1 or type(d.get('qty',1)) is not int:return defer('수량은 1개만 처리할 수 있습니다.')
 if g not in GRADES:return defer('등급은 A, B, C 중 하나여야 합니다.')
 if type(p) is not int or p<=0:return defer('가격은 양의 정수 credits여야 합니다.')
 try:stock=inv(k)
 except Exception:return defer('시장 재고를 조회하지 못했습니다.')
 now=int(time.time());cs=[u for u in stock if str(u.get('sku','')).lower()==sku and u.get('grade')==g and u.get('list_price')==p and (not u.get('expires_at') or u['expires_at']>now+3700)]
 if not cs:return defer('조건에 맞고 1시간 이상 유효한 재고가 없습니다.')
 u=cs[0];payload={'id':str(uuid.uuid4()),'shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':p,'task':str(a.get('task_id') or a.get('context_id') or uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':0}
 try:jwt=k.sign_jwt(payload,'shop')
 except Exception:return defer('재고는 확인됐지만 결제서 서명에 실패했습니다.')
 return {'reply':f'{u["sku"]} {g}급 1개, {p:,}원입니다. 등급은 시장 재고 기록 기준이에요.','data':{'checkout_jwt':jwt},'state':'completed'}
