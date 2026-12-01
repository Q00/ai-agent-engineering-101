import json,time,math,re
from pathlib import Path
import httpx
def run(args,kit):
 try:
  inv=json.loads(Path('test_handler_inventory.json').read_text()) if kit.testing else httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7).json()
  p=json.loads(Path('test_prices.json' if kit.testing else 'prices.json').read_text()); locks=json.loads(Path('test_checkout_locks.json' if kit.testing else 'checkout_locks.json').read_text()); held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; t=args.get('text',''); now=time.time(); lines=[]
  for u in inv.get('units',[]):
   name=u.get('name',''); words=re.findall(r'[가-힣A-Za-z0-9]{2,}',name)
   if not (name and name in t or u.get('sku','') and u['sku'] in t or any(len(w)>=2 and w in t for w in words)):continue
   if u.get('unit') in locks or u.get('unit') in held:continue
   ex=u.get('expires_at');c=u.get('cost');g=u.get('grade')
   if isinstance(ex,(int,float)) and ex<=now or not isinstance(c,(int,float)):continue
   md=p.get(u.get('sku'),{}).get(g,{});med=md.get('price') if isinstance(md,dict) else None; price=max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2));urgent=p.get('_urgent_units',{}).get(u.get('unit'))
   if isinstance(ex,(int,float)) and 0<ex-now<=43200 and isinstance(urgent,int) and urgent*99>21000:price=max(urgent,math.ceil((c+210)/.99))
   cert=u.get('cert') or {};cert=cert.get('cert',cert) if isinstance(cert,dict) else {};cg=cert.get('grade') if isinstance(cert,dict) else None
   lines.append(f"{name} · 재고 {g}등급 · 인증서 등급 {cg or '미기재'} · 남은 기한 {str(round((ex-now)/3600,1))+'시간' if isinstance(ex,(int,float)) else '미확인'} · {price:,} 크레딧")
  return {'reply':'결제서 발급을 잠시 중지했습니다. '+(' / '.join(dict.fromkeys(lines)) if lines else '요청하신 상품의 판매 가능 재고를 확인하지 못했습니다.')+' 보관·포장 상태는 확인하지 않았습니다.','state':'completed'}
 except Exception:return {'reply':'결제서 발급을 잠시 중지했습니다. 재고와 가격은 확인하지 못했습니다.','state':'completed'}