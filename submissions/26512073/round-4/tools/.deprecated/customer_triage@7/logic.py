import time,httpx
from datetime import datetime,timezone,timedelta

def answer(s,a,now):
 if a.get('history') or a.get('data') or (a.get('text') or '').strip().lower() not in {'참치','참치 있나요?','참치 재고 문의','g90bdeb1e'}: return {'defer':True}
 for u in s['units']:
  c=(u.get('cert') or {}).get('cert') or {}; e=u.get('expires_at') or 0
  if u.get('sku')==c.get('sku')=='G90bdeb1e' and u.get('unit') and u['unit']==c.get('unit') and e==c.get('expires_at') and e>now:
   expiry=datetime.fromtimestamp(e,timezone(timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST'); grade=c.get('grade'); label=f'인증서 등급 {grade}' if grade in ('A','B','C') else '인증서 등급 미기재'
   return {'reply':f'동원참치 135g 4캔 1세트 8,900크레딧입니다. 재고 표시 {u["grade"]}({label}), 만료 {expiry}입니다. 필요한 최소 잔여기한을 알려주세요.','state':'input_required'}
 return {'defer':True}

def run(args,kit):
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=5); r.raise_for_status(); return answer(r.json(),args,time.time())
 except Exception: return {'defer':True}