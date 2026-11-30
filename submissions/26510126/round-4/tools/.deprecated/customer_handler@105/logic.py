import json,math,re,time,uuid,fcntl,os
from pathlib import Path
import httpx

def run(args,kit):
 try:
  testing=kit.testing
  if testing:
   inv=json.loads(Path('test_handler_inventory.json').read_text()); prices=json.loads(Path('test_prices.json').read_text())
  else:
   r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7); r.raise_for_status(); inv=r.json(); prices=json.loads(Path('prices.json').read_text())
  text=str(args.get('text','')); words=re.findall(r'[가-힣A-Za-z0-9]{2,}',text); now=time.time(); codes=set(re.findall(r'G[0-9a-f]{8}',text)); rows=[]
  def price(u):
   c=u.get('cost'); e=prices.get(u.get('sku'),{}); g=e.get(u.get('grade'),{}) if isinstance(e,dict) else {}; med=g.get('price') if isinstance(g,dict) else None
   if not isinstance(c,(int,float)): return None
   return max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2))
  def info(u):
   exp=u.get('expires_at'); h=f'{max(0,(exp-now)/3600):.1f}시간' if isinstance(exp,(int,float)) else '미확인'; cert=u.get('cert'); cg=cert.get('grade') if isinstance(cert,dict) else None
   return f"{u.get('name')} · 재고 {u.get('grade')}등급 · 인증서 등급 {cg or '미기재'} · 남은 기한 {h} · 가격 {price(u):,} 크레딧"
  for u in inv.get('units',[]):
   if price(u) is not None and (u.get('sku') in text or any(w in u.get('name','') for w in words)): rows.append(u)
  buy=len(codes)==1 and '결제서' in text and re.search('부탁|보내|발급',text) and not re.search('이하|이상|미만|초과|제외|말고|빼고|않|아니|마세요|조건|괜찮|시간|등급만|사이즈|크기|맞으면|안 할|하지 않|구매하지',text)
  if buy:
   held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; path='test_checkout_locks.json' if testing else 'checkout_locks.json'
   with open(path,'r+',encoding='utf-8') as f:
    fcntl.flock(f,fcntl.LOCK_EX); locks=json.load(f)
    for u in rows:
     uid=u.get('unit'); exp=u.get('expires_at'); g=u.get('grade')
     if u.get('sku') not in codes or not uid or uid in held or uid in locks or g not in ('A','B','C') or not ((isinstance(exp,(int,float)) and exp>now) or (u.get('kind')=='goods' and exp is None)): continue
     issued=int(now); cid='co-'+uuid.uuid4().hex[:12]; payload={'id':cid,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price(u),'task':args.get('task_id') or 't-'+uuid.uuid4().hex[:12],'currency':'credits','iat':issued,'unit':uid,'warranty_hours':0,'cert':u.get('cert'),'claim':g}; token=kit.sign_jwt(payload,'shop'); locks[uid]=[cid,issued]; f.seek(0); json.dump(locks,f,ensure_ascii=False); f.truncate(); f.flush(); os.fsync(f.fileno())
     return {'reply':info(u)+' 결제서를 보내드립니다. 보관·포장 상태는 확인하지 않았습니다.','state':'completed','data':{'checkout_jwt':token,'payload':payload}}
  return {'reply':('\n'.join(info(u) for u in rows[:5]) if rows else '말씀하신 품목의 실제 재고를 확인하지 못했습니다.')+' 보관·포장 상태와 예약 가능 여부는 확인하지 않았습니다.','state':'completed'}
 except Exception:
  return {'reply':'지금 재고와 결제 가능 여부를 안전하게 확인하지 못했습니다. 잠시 후 다시 문의해 주세요.','state':'completed'}