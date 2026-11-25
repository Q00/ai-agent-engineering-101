import time,httpx
from datetime import datetime,timezone,timedelta

def answer(s,a,now):
 t=(a.get('text') or '').strip().lower()
 if a.get('data') or a.get('history'): return {'defer':True}
 if t not in {'재고 문의','참치','참치 있나요?','참치 재고 문의','g90bdeb1e'}: return {'defer':True}
 units=s['units']
 for u in units:
  if u.get('sku')=='G90bdeb1e' and u.get('expires_at',0)>now:
   expiry=datetime.fromtimestamp(u['expires_at'],timezone(timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST')
   return {'reply':f'동원 참치 4캔(살코기 2캔+고추 2캔) 1세트, 10,900크레딧입니다. 시장 재고 표기 {u["grade"]}등급, 기한 {expiry}입니다. 구매 원하시면 필요한 최소 잔여기한을 알려 주세요.','state':'input_required'}
 if not units or t!='재고 문의': return {'reply':'현재 문의하신 상품의 판매 가능 재고가 없습니다.','state':'input_required'}
 return {'defer':True}

def run(args,kit):
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=5); r.raise_for_status()
  return answer(r.json(),args,time.time())
 except Exception: return {'defer':True}