import re,time,uuid,httpx
SKU=r'g[0-9a-f]{8}'; GRADES='ABC'
def defer(x): return {'defer':True,'why':x}
def run(a,k):
 d=dict(a.get('data') or {});t=str(a.get('text') or '').strip()
 if d.get('checkout') is not True:
  sm=re.search(rf'(?<![a-z0-9])({SKU})(?![a-z0-9])',t.lower())
  gm=re.search(r'\b([ABC])\s*(?:등급|급)\b',t,re.I)
  pm=re.search(r'([0-9][0-9,]*)\s*(?:원|credits)\b',t,re.I)
  if sm and re.search(r'(구매|결제|살)',t) and (not gm or not pm): return defer('SKU·등급·가격을 모두 명확히 알려 주세요.')
  if not sm:return defer('단일 상품의 SKU와 구매 조건을 명확히 알려 주세요.')
  if not gm or not pm:return defer('SKU·등급·가격을 모두 명확히 알려 주세요.')
  if re.search(r'(조건|가능|맞으면|되면|있으면|다면|라면)',t):return defer('조건부 구매 의사라 결제서를 발급하지 않습니다.')
  d.update(sku=sm.group(1),grade=gm.group(1).upper(),price=int(pm.group(1).replace(',','')))
 sku=str(d.get('sku','')).lower();g=str(d.get('grade','')).upper();p=d.get('price')
 if not re.fullmatch(SKU,sku) or g not in GRADES or type(p) is not int or p<=0:return defer('SKU·등급·가격을 정확히 알려 주세요.')
 if d.get('qty',1)!=1:return defer('수량은 1개만 처리할 수 있습니다.')
 try:
  r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15);units=r.json()['units']
 except Exception:return defer('시장 재고를 조회하지 못했습니다.')
 now=int(time.time());cs=[u for u in units if str(u.get('sku','')).lower()==sku and u.get('grade')==g and u.get('list_price')==p and (not u.get('expires_at') or u['expires_at']>now+3700)]
 if not cs:return defer('조건에 맞고 1시간 이상 유효한 재고가 없습니다.')
 u=cs[0];payload={'id':str(uuid.uuid4()),'shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':p,'task':str(a.get('task_id') or a.get('context_id') or uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':0}
 try: jwt=k.sign_jwt(payload,'shop')
 except Exception:return defer('재고는 확인됐지만 결제서 서명에 실패했습니다.')
 return {'reply':f'{u["sku"]} {g}급 1개, {p:,}원입니다. 등급은 시장 재고 기록 기준이에요.','data':{'checkout_jwt':jwt},'state':'completed'}
