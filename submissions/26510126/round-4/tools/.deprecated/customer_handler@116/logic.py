import json,math,time,re
from pathlib import Path
import httpx
def run(args,kit):
 try:
  inv=json.loads(Path('test_handler_inventory.json').read_text()) if kit.testing else httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7).json()
  p=json.loads(Path('test_prices.json' if kit.testing else 'prices.json').read_text()); locks=json.loads(Path('test_checkout_locks.json' if kit.testing else 'checkout_locks.json').read_text()); held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; t=str(args.get('text','')); out=[]
  for u in inv.get('units',[]):
   n=u.get('name',''); words=[w for w in re.findall(r'[가-힣]{2,}',n) if w not in ('국내산','가정용','냉장','상품','혼합')]; e=u.get('expires_at'); c=u.get('cost'); uid=u.get('unit')
   if uid in locks or uid in held or isinstance(e,(int,float)) and e<=time.time() or not isinstance(c,(int,float)):continue
   if u.get('sku') not in t and not any(w in t for w in words):continue
   g=u.get('grade'); v=p.get(u.get('sku'),{}).get(g,{}); med=v.get('price') if isinstance(v,dict) else None; price=max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2)); urgent=p.get('_urgent_units',{}).get(uid)
   if isinstance(e,(int,float)) and 0<e-time.time()<=43200 and isinstance(urgent,int) and urgent>210/.99:price=urgent
   cert=u.get('cert') or {}; cert=cert.get('cert',cert); cg=cert.get('grade') if isinstance(cert,dict) else None; h=f'{(e-time.time())/3600:.1f}시간' if isinstance(e,(int,float)) else '미확인'
   out.append(f'{n} · 실측 {g}등급 · 증명서 {cg or "미기재"} · 남은 기한 {h} · {price:,} 크레딧')
  return {'reply':('\n'.join(out[:8]) if out else '요청하신 상품의 판매 가능 재고를 확인하지 못했습니다.')+'\n결제서는 점검 중 잠시 중지했습니다. 보관·포장 상태는 확인하지 않았습니다.','state':'completed'}
 except Exception:
  return {'reply':'재고를 지금 확인하지 못했습니다. 결제서는 점검 중 잠시 중지했습니다.','state':'completed'}