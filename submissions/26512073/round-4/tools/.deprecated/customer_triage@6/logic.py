import time,httpx
from datetime import datetime,timezone,timedelta

OFFERS=[({'참치','참치 있나요?','참치 재고 문의','g90bdeb1e'},'G90bdeb1e','동원참치 135g 4캔(살코기 2캔+고추 2캔)','8,900'),({'계란','계란 있나요?','계란 재고 문의','gab7c8b3d'},'Gab7c8b3d','한계란 무항생제 유정란 20구','8,290')]

def answer(s,a,now):
 t=(a.get('text') or '').strip().lower()
 if a.get('data') or a.get('history'): return {'defer':True}
 for aliases,sku,name,price in OFFERS:
  if t not in aliases: continue
  for u in s['units']:
   c=(u.get('cert') or {}).get('cert') or {}
   exp=u.get('expires_at') or 0
   if u.get('sku')==sku and c.get('sku')==sku and c.get('unit')==u.get('unit') and exp==c.get('expires_at') and exp>now:
    e=datetime.fromtimestamp(exp,timezone(timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST')
    g=c.get('grade'); label=f'인증서 등급 {g}' if g in ('A','B','C') else '인증서 등급 미기재'
    return {'reply':f'{name} 1개, {price}크레딧입니다. 재고 표시 {u["grade"]}({label}), 유통기한 {e}입니다. 필요한 최소 잔여기한을 알려주세요.','state':'input_required'}
 return {'defer':True}

def run(args,kit):
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=5); r.raise_for_status()
  return answer(r.json(),args,time.time())
 except Exception: return {'defer':True}