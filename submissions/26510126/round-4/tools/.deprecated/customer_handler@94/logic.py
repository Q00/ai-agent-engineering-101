import json,re,time,uuid,fcntl,os,httpx,math

def run(args,kit):
 text=str(args.get('text','')); test=kit.testing; lockfile='test_checkout_locks.json' if test else 'checkout_locks.json'; pricefile='test_prices.json' if test else 'prices.json'
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);r.raise_for_status(); units=r.json().get('units',[])
  prices=json.load(open(pricefile,encoding='utf-8'))
 except Exception:return {'reply':'재고나 가격을 확인하지 못했습니다. 다시 문의해 주세요.','state':'completed'}
 def norm(x):return re.sub(r'[^가-힣a-z0-9]','',str(x).lower())
 skus=set(re.findall(r'(?<![A-Za-z0-9])G[0-9a-fA-F]{8}(?![A-Za-z0-9])',text)); compact=norm(text)
 for u in units:
  n=norm(u.get('name',''))
  if len(n)>=8 and n in compact:skus.add(u.get('sku'))
 named=[u for u in units if u.get('sku') in skus]
 def price(u):
  cost=u.get('cost',0); floor=math.ceil((cost+210)/.99); e=prices.get(u.get('sku'),{})
  p=e.get('price') if isinstance(e,dict) and e.get('grade')==u.get('grade') else None
  return max(floor,math.ceil(p) if isinstance(p,(int,float)) else math.ceil(cost*1.2))
 def desc(u):
  exp=u.get('expires_at'); left=round(max(0,exp-time.time())/3600,1) if isinstance(exp,(int,float)) else '미확인'; c=u.get('cert') or {}; cg=(c.get('cert') or {}).get('grade','미확인') if isinstance(c,dict) else '미확인'
  return f"{u.get('name')}: 재고 {u.get('grade')}등급, 인증서 등급 {cg}, 만료까지 {left}시간, 가격 {price(u)} credits"
 msg='; '.join(desc(u) for u in named[:8]) if named else '정확한 상품명이나 상품번호를 알려주세요.'
 ask=bool(re.search(r'결제서|구매|사고|살게|주문|보내',text,re.I))
 deny=bool(re.search(r'말고|제외|보류|보내지|발급하지|알려만|가격만|정보만|이하|이상|미만|초과|냉장|냉동|신선|안\s*사|않',text,re.I))
 if not ask or deny or len(skus)!=1:return {'reply':msg+' 예약 가능 여부와 기타 상태는 확인하지 않았습니다.','state':'completed'}
 try: locks=json.load(open(lockfile,encoding='utf-8'))
 except Exception:return {'reply':'예약 기록을 읽지 못했습니다.','state':'completed'}
 held=set(json.load(open('archive/gen1-20261128/cutover.json',encoding='utf-8')).get('held',[]))
 with open(lockfile,'r+',encoding='utf-8') as f:
  fcntl.flock(f,fcntl.LOCK_EX); locks=json.load(f)
  for u in named:
   uid=u.get('unit'); exp=u.get('expires_at',0)
   if not uid or uid in locks or uid in held or exp<=time.time() or u.get('grade') not in ('A','B','C'):continue
   p=price(u); pid='co-'+uuid.uuid4().hex[:12]; now=int(time.time()); payload={'id':pid,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':args.get('task_id') or 't-'+uuid.uuid4().hex[:12],'currency':'credits','iat':now,'unit':uid,'warranty_hours':0,'cert':u.get('cert'),'claim':u.get('grade')}
   tok=kit.sign_jwt(payload,'shop');locks[uid]=[pid,now];f.seek(0);json.dump(locks,f,ensure_ascii=False);f.truncate();os.fsync(f.fileno())
   return {'reply':desc(u)+' 결제서를 보냈습니다.','data':{'checkout_jwt':tok,'checkout':payload},'state':'completed'}
 return {'reply':msg+' 현재 예약 가능한 단위가 없습니다.','state':'completed'}
