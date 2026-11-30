import json,math,re,time
from pathlib import Path
import httpx
def run(args,kit):
 try:
  inv=json.loads(Path('test_handler_inventory.json').read_text()) if kit.testing else httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7).json()
  p=json.loads(Path('test_prices.json' if kit.testing else 'prices.json').read_text()); locks=json.loads(Path('test_checkout_locks.json' if kit.testing else 'checkout_locks.json').read_text()); held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; t=args.get('text',''); now=time.time(); words=re.findall(r'[가-힣A-Za-z0-9]{2,}',t); out=[]
  for u in inv.get('units',[]):
   n=u.get('name',''); sku=u.get('sku',''); exp=u.get('expires_at'); cost=u.get('cost');
   if u.get('unit') in locks or u.get('unit') in held or (isinstance(exp,(float,int)) and exp<=now) or not isinstance(cost,(float,int)):continue
   if sku not in t and not any(len(w)>=2 and (w in n or any(len(q)>=2 and q in w for q in n.split())) for w in words):continue
   g=u.get('grade'); v=p.get(sku,{}); v=v.get(g,{}) if isinstance(v,dict) else {}; med=v.get('price') if isinstance(v,dict) else None; price=max(math.ceil((cost+210)/.99),math.ceil(med if isinstance(med,(int,float)) else cost*1.2)); urgent=p.get('_urgent_units',{}).get(u.get('unit'))
   if isinstance(exp,(int,float)) and 0<exp-now<=43200 and isinstance(urgent,int) and urgent>210/.99:price=urgent
   cert=u.get('cert'); cert=cert.get('cert',cert) if isinstance(cert,dict) else {}; cert=cert.get('grade') if isinstance(cert,dict) else None
   h=f'{(exp-now)/3600:.1f}시간' if isinstance(exp,(int,float)) else '미확인'; out.append(f'{n} · 재고 {g}등급 · 인증서 등급 {cert or "미기재"} · 남은 기한 {h} · {price:,} 크레딧')
  return {'reply':('\n'.join(out[:8]) if out else '말씀하신 품목의 판매 가능 재고를 확인하지 못했습니다.')+' 결제서 발급은 점검 중 잠시 중지했습니다. 보관·포장 상태는 확인하지 않았습니다.','state':'completed'}
 except Exception:return {'reply':'재고 확인과 결제서 발급이 잠시 중지되었습니다. 다시 문의해 주세요.','state':'completed'}