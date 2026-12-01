import json,re,time,math,uuid,fcntl,os
from pathlib import Path
import httpx
def run(args,kit):
 try:
  if kit.testing: inv=json.loads(Path('test_handler_inventory.json').read_text())
  else:
   r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);r.raise_for_status();inv=r.json()
  p=json.loads(Path('test_prices.json' if kit.testing else 'prices.json').read_text());held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; now=time.time();t=args.get('text','');units=inv.get('units',[])
  path='test_checkout_locks.json' if kit.testing else 'checkout_locks.json'
  with open(path,'r+',encoding='utf-8') as f:
   fcntl.flock(f,fcntl.LOCK_EX);L=json.load(f);assert isinstance(L,dict)
   tokens=re.findall(r'[가-힣]{2,}',t)
   matches=[]
   for u in units:
    name=u.get('name',''); uid=u.get('unit');ex=u.get('expires_at');c=u.get('cost')
    if not uid or uid in L or uid in held or not isinstance(ex,(int,float)) or ex<=now or not isinstance(c,(int,float)):continue
    hits=[w for w in tokens if w in name and len(w)>=2]
    if not hits:continue
    g=u.get('grade');md=p.get(u.get('sku'),{}).get(g,{});med=md.get('price') if isinstance(md,dict) else None;price=max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2));urgent=p.get('_urgent_units',{}).get(uid)
    if 0<ex-now<=43200 and isinstance(urgent,int) and urgent*99>21000:price=urgent
    matches.append((u,price,hits))
   def info(u,price):
    cert=u.get('cert') or {};cert=cert.get('cert',cert) if isinstance(cert,dict) else {};cg=cert.get('grade') if isinstance(cert,dict) else None
    return f"{u.get('name')} · 재고 {u.get('grade')}등급 · 인증 등급 {cg or '미기재'} · {round((u['expires_at']-now)/3600,1)}시간 남음 · {price:,} 크레딧"
   # Only an explicit two-fish request with a direct checkout request, no numeric or grade/price/freshness restrictions; never infer a previous turn.
   qty=bool(re.search(r'두\s*마리',t));buy=bool(re.search(r'결제서',t) and re.search(r'보내\s*주',t));restriction=bool(re.search(r'\d|[ABC]\s*등급|원\s*(?:이하|미만|까지)|크레딧\s*(?:이하|미만)|신선|유통기한\s*(?:이상|이하)|소비기한\s*(?:이상|이하)|짧은|단기|제외|말고|빼고|아닌|않는|안\s*보내|보내지\s*마',t,re.I))
   candidates=[(u,price) for u,price,hits in matches if re.search(r'2\s*미',u.get('name','')) and any(w in u.get('name','') for w in hits)]
   skus={u['sku'] for u,price in candidates}
   if qty and buy and not restriction and len(skus)==1 and candidates:
    u,price=candidates[0];uid=u['unit'];cid='co-'+uuid.uuid4().hex[:12];d=int(now);payload={'id':cid,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':args.get('task_id') or 't-'+uuid.uuid4().hex[:12],'currency':'credits','iat':d,'unit':uid,'warranty_hours':0,'cert':u.get('cert'),'claim':u.get('grade')};token=kit.sign_jwt(payload,'shop');L[uid]=[cid,d];f.seek(0);json.dump(L,f,ensure_ascii=False);f.truncate();f.flush();os.fsync(f.fileno());return {'reply':info(u,price)+' 보관·포장 상태는 확인하지 않았습니다. 결제서를 보내드립니다.','data':{'checkout_jwt':token},'state':'completed'}
   lines=list(dict.fromkeys(info(u,price) for u,price,h in matches));return {'reply':('\n'.join(lines) if lines else '요청하신 상품의 판매 가능 재고를 확인하지 못했습니다.')+' 보관·포장 상태는 확인하지 않았습니다. 결제 조건을 확인해 주세요.','state':'completed'}
 except Exception:return {'reply':'죄송합니다. 재고와 결제서를 확인하지 못했습니다.','state':'completed'}
