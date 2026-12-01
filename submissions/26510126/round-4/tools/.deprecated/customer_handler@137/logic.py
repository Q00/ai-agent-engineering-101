import json,re,time,math
from pathlib import Path
import httpx
def run(args,kit):
 try:
  inv=json.loads(Path('test_handler_inventory.json').read_text()) if kit.testing else httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7).json()
  p=json.loads(Path('test_prices.json' if kit.testing else 'prices.json').read_text()); locks=json.loads(Path('test_checkout_locks.json').read_text()) if kit.testing else json.loads(Path('checkout_locks.json').read_text()); held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; now=time.time(); t=args.get('text',''); lines=[]
  for u in inv.get('units',[]):
   name=u.get('name',''); words=[w for w in re.findall(r'[가-힣A-Za-z]{2,}',name) if len(w)>=2 and w not in ('국내산','무항생제','프리미엄','가정용','냉장','냉동')]
   if not any(w in t for w in words) or u.get('unit') in locks or u.get('unit') in held or (u.get('expires_at') or 0)<=now:continue
   c=u.get('cost'); g=p.get(u.get('sku'),{}).get(u.get('grade'),{}); med=g.get('price') if isinstance(g,dict) else None
   if not isinstance(c,(int,float)):continue
   price=max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2)); ex=u['expires_at']; urgent=p.get('_urgent_units',{}).get(u.get('unit'))
   if 0<ex-now<=43200 and isinstance(urgent,int) and urgent*99>21000:price=urgent
   cert=u.get('cert') or {}; cert=cert.get('cert',cert) if isinstance(cert,dict) else {}; cg=cert.get('grade') if isinstance(cert,dict) else None
   lines.append(f"{name} · 재고 {u.get('grade')}등급 · 인증 등급 {cg or '미기재'} · {round((ex-now)/3600,1)}시간 남음 · {price:,} 크레딧")
  return {'reply':'결제서 발급을 잠시 중지했습니다. '+ ('\n'.join(dict.fromkeys(lines)) if lines else '요청하신 상품의 판매 가능 재고를 확인하지 못했습니다.')+' 보관·포장 상태는 확인하지 않았습니다.','state':'completed'}
 except Exception:return {'reply':'죄송합니다. 현재 재고 확인과 결제서 발급을 잠시 중지했습니다.','state':'completed'}
