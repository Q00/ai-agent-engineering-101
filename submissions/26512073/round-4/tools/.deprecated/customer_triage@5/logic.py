import time,httpx
from datetime import datetime,timezone,timedelta

def answer(s,a,now):
 t=(a.get('text') or '').strip().lower()
 if a.get('data') or a.get('history') or t not in {'참치','참치 있나요?','참치 재고 문의','g90bdeb1e'}: return {'defer':True}
 for u in s['units']:
  c=(u.get('cert') or {}).get('cert') or {}
  if u.get('sku')=='G90bdeb1e' and c.get('sku')==u['sku'] and c.get('unit')==u.get('unit') and (u.get('expires_at') or 0)==c.get('expires_at') and u['expires_at']>now:
   e=datetime.fromtimestamp(u['expires_at'],timezone(timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST')
   g=c.get('grade'); label=f'인증서 등급 {g}' if g in ('A','B','C') else '인증서 등급 미기재'
   return {'reply':f'동원참치 135g 4캔(살코기 2캔+고추 2캔) 1세트, 8,900크레딧입니다. 재고상 등급 {u["grade"]}({label}), 유통기한 {e}입니다. 필요한 최소 잔여 유통기한을 알려 주세요.','state':'input_required'}
 return {'defer':True}

def run(args,kit):
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=5); r.raise_for_status()
  return answer(r.json(),args,time.time())
 except Exception: return {'defer':True}