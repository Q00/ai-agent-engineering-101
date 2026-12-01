import json,time,re
from pathlib import Path
import httpx
def run(args,kit):
 try:
  inv=json.loads(Path('test_handler_inventory.json').read_text()) if kit.testing else httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7).json()
  locks=json.loads(Path('test_checkout_locks.json' if kit.testing else 'checkout_locks.json').read_text()); held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; prices=json.loads(Path('test_prices.json' if kit.testing else 'prices.json').read_text()); t=args.get('text',''); now=time.time(); out=[]
  for u in inv.get('units',[]):
   if u.get('unit') in locks or u.get('unit') in held or (u.get('expires_at') is not None and u['expires_at']<=now):continue
   words=re.findall(r'[가-힣]{2,}',u.get('name','')); match=any(w in t for w in words)
   if not match:continue
   ex=u.get('expires_at'); cert=u.get('cert') or {}; cert=cert.get('cert',cert) if isinstance(cert,dict) else {}; cg=cert.get('grade') if isinstance(cert,dict) else None
   out.append(f"{u.get('name')} · 재고 {u.get('grade')}등급 · 인증서 등급 {cg or '미기재'} · 남은 기한 {round((ex-now)/3600,1) if isinstance(ex,(int,float)) else '미확인'}시간 · 가격 확인 필요")
  return {'reply':('결제서 발급을 잠시 중지했습니다. 보관·포장 상태는 확인하지 않았습니다.\n'+'\n'.join(out[:15])),'state':'completed'}
 except Exception:return {'reply':'죄송합니다. 재고 확인과 결제서 발급을 잠시 중지했습니다.','state':'completed'}
