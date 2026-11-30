import json,time,re,math
from pathlib import Path
import httpx

def run(args,kit):
 try:
  if kit.testing:
   inv=json.loads(Path('test_handler_inventory.json').read_text()); p=json.loads(Path('test_prices.json').read_text())
  else:
   r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7); r.raise_for_status(); inv=r.json(); p=json.loads(Path('prices.json').read_text())
  text=str(args.get('text','')); held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; locks=json.loads(Path('test_checkout_locks.json' if kit.testing else 'checkout_locks.json').read_text()); now=time.time(); rows=[]
  for u in inv.get('units',[]):
   name=u.get('name',''); words=[w for w in re.findall(r'[가-힣A-Za-z]{2,}',name) if w not in {'국내산','상품','신선','냉장','국산'}]; exp=u.get('expires_at'); c=u.get('cost')
   if u.get('unit') in held or u.get('unit') in locks or (isinstance(exp,(int,float)) and exp<=now) or not isinstance(c,(int,float)) or not any(w in text for w in words): continue
   g=u.get('grade'); z=p.get(u.get('sku'),{}); z=z.get(g,{}) if isinstance(z,dict) else {}; med=z.get('price') if isinstance(z,dict) else None; urgent=p.get('_urgent_units',{}).get(u.get('unit')); price=urgent if isinstance(exp,(int,float)) and 0<exp-now<=43200 and isinstance(urgent,int) and urgent>210/.99 else max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2)); cert=u.get('cert'); cert=cert.get('cert',cert) if isinstance(cert,dict) else {}; cg=cert.get('grade') if isinstance(cert,dict) else None; left=f'{(exp-now)/3600:.1f}시간' if isinstance(exp,(int,float)) else '미확인'; rows.append(f'{name} · 실측 {g}등급 · 인증서 등급 {cg or "미기재"} · 남은 기한 {left} · {price:,}크레딧')
  return {'reply': ('\n'.join(rows[:8])+'\n' if rows else '해당 품목을 명확히 확인하지 못했습니다. ')+'현재 결제서 발급을 잠시 중단했습니다. 보관·포장 상태는 확인하지 않았습니다.','state':'completed'}
 except Exception:
  return {'reply':'죄송합니다. 현재 재고 확인과 결제서 발급을 잠시 중단했습니다.','state':'completed'}
