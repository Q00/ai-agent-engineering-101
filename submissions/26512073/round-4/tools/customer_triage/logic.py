import time,httpx
from datetime import datetime,timezone,timedelta

def answer(s,a,now):
 if a.get('history') or a.get('data'): return {'defer':True}
 t=(a.get('text') or '').strip().lower()
 if t in {'참치','참치 있나요?','참치 재고 문의','g90bdeb1e'}: sku,unit,name,price='G90bdeb1e','u-7fd0d3ea044d','동원참치 135g 4캔','8,900'
 elif t in {'병아리콩','병아리콩 있나요?','병아리콩 재고 문의','gdd4e436d'}: sku,unit,name,price='Gdd4e436d','u-3509329fef60','병아리콩 4kg (2kg×2봉)','9,990'
 else: return {'defer':True}
 for u in s['units']:
  c=(u.get('cert') or {}).get('cert') or {}; e=u.get('expires_at') or 0
  if u.get('sku')==c.get('sku')==sku and u.get('unit')==c.get('unit')==unit and e==c.get('expires_at') and e>now:
   expiry=datetime.fromtimestamp(e,timezone(timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST'); grade=c.get('grade'); label=f'인증서 등급 {grade}' if grade in ('A','B','C') else '인증서 등급 미기재'
   return {'reply':f'{name} 1세트 {price}크레딧입니다. 재고 표시 {u["grade"]}({label}), 만료 {expiry}입니다. 구매를 원하시면 필요한 최소 잔여기한을 알려주세요. 결제서 발급 전에 재고를 다시 확인하겠습니다.','state':'input_required'}
 return {'defer':True}

def run(args,kit):
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=5); r.raise_for_status(); return answer(r.json(),args,time.time())
 except Exception: return {'defer':True}