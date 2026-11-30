import json,time,math,re
from pathlib import Path
import httpx

def run(args,kit):
 try:
  if kit.testing: inv=json.loads(Path('test_handler_inventory.json').read_text()); p=json.loads(Path('test_prices.json').read_text()); locks=json.loads(Path('test_checkout_locks.json').read_text())
  else:
   r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7); r.raise_for_status(); inv=r.json(); p=json.loads(Path('prices.json').read_text()); locks=json.loads(Path('checkout_locks.json').read_text())
  held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; t=args.get('text',''); now=time.time(); rows=[]
  for u in inv.get('units',[]):
   if u.get('unit') in held or u.get('unit') in locks or (u.get('expires_at') is not None and u['expires_at']<=now): continue
   name=u.get('name',''); words=[x for x in re.findall(r'[가-힣A-Za-z]{2,}',name) if x not in ('국내산','가정용','신선','상품')]
   if u.get('sku') not in t and not any(x in t for x in words): continue
   c=u.get('cost'); g=u.get('grade'); e=p.get(u.get('sku'),{}).get(g,{}); med=e.get('price') if isinstance(e,dict) else None
   if not isinstance(c,(int,float)): continue
   price=max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2)); exp=u.get('expires_at'); left=f'{max(0,(exp-now)/3600):.1f}시간' if isinstance(exp,(int,float)) else '미확인'; cert=u.get('cert') or {}; cert=cert.get('cert',cert) if isinstance(cert,dict) else {}; cg=cert.get('grade') if isinstance(cert,dict) else None
   rows.append(f'{name} · 실측 {g}등급 · 인증서 {cg or "미기재"} · 남은 기한 {left} · {price:,}크레딧')
  return {'reply':'결제서 발급을 일시 중지했습니다. '+ ('\n'.join(rows[:10]) if rows else '요청하신 품목의 판매 가능 재고는 확인하지 못했습니다.')+' 보관·포장 상태는 확인하지 않았습니다.','state':'completed'}
 except Exception: return {'reply':'결제서 발급을 일시 중지했습니다. 재고와 상태는 현재 확인하지 못했습니다.','state':'completed'}
