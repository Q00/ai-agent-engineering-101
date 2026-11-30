import json,math,re,time
from pathlib import Path
import httpx

def run(args,kit):
 try:
  if kit.testing:
   inv=json.loads(Path('test_handler_inventory.json').read_text()); p=json.loads(Path('test_prices.json').read_text()); locks=json.loads(Path('test_checkout_locks.json').read_text())
  else:
   r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7); r.raise_for_status(); inv=r.json(); p=json.loads(Path('prices.json').read_text()); locks=json.loads(Path('checkout_locks.json').read_text())
  held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; t=args.get('text',''); now=time.time(); out=[]
  stop={'국내산','가정용','상품','재고','가격','등급','결제서','소비기한','부탁','서명','실제','확인','가능','주세요','있으면','알려주세요','냉장'}
  for u in inv.get('units',[]):
   if u.get('unit') in held or u.get('unit') in locks or (isinstance(u.get('expires_at'),(int,float)) and u['expires_at']<=now):continue
   n=u.get('name',''); words=[w for w in re.findall(r'[가-힣A-Za-z0-9]{2,}',n) if w not in stop];
   if u.get('sku') not in t and not any(w in t for w in words):continue
   c=u.get('cost');
   if not isinstance(c,(int,float)):continue
   g=u.get('grade'); e=p.get(u.get('sku'),{}); q=e.get(g,{}) if isinstance(e,dict) else {}; med=q.get('price') if isinstance(q,dict) else None; price=max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2)); exp=u.get('expires_at'); urgent=p.get('_urgent_units',{}).get(u.get('unit'))
   if isinstance(exp,(int,float)) and 0<exp-now<=43200 and isinstance(urgent,int) and urgent>210/.99:price=urgent
   cert=u.get('cert'); d=cert.get('cert',cert) if isinstance(cert,dict) else {}; cg=d.get('grade') if isinstance(d,dict) else None
   h=f'{(exp-now)/3600:.1f}시간' if isinstance(exp,(int,float)) else '미확인'; out.append(f'{n} · 실측 {g}등급 · 증명서 등급 {cg or "미기재"} · 남은 기한 {h} · {price:,} 크레딧')
  return {'reply': ('\n'.join(out[:8]) if out else '말씀하신 품목의 판매 가능 재고를 확인하지 못했습니다.')+' 현재 결제서 발행은 일시 중단 중이며 보관·포장 상태는 확인하지 않았습니다.','state':'completed'}
 except Exception:
  return {'reply':'재고와 가격을 안전하게 확인하지 못했습니다. 결제서 발행은 일시 중단 중입니다.','state':'completed'}
