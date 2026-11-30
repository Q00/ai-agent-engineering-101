import json,time,httpx,re,math,fcntl,uuid,os

def run(args,kit):
 text=str(args.get('text',''));now=time.time()
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);r.raise_for_status();units=r.json().get('units',[])
  with open('test_prices.json' if kit.testing else 'prices.json',encoding='utf-8') as f:prices=json.load(f)
 except Exception:
  return {'reply':'재고나 가격을 확인하지 못했습니다. 다시 문의해 주세요.','state':'completed'}
 def floor(u):
  c=u.get('cost');return math.ceil((c+210)/.99) if isinstance(c,(int,float)) else None
 def price(u):
  fl=floor(u)
  if fl is None:return None
  entry=prices.get(u.get('sku'),{});p=entry.get('price') if isinstance(entry,dict) and entry.get('grade')==u.get('grade') else None
  normal=max(fl,math.ceil(p) if isinstance(p,(int,float)) else math.ceil(u['cost']*1.2))
  ds=prices.get('_urgent_units',{});d=ds.get(u.get('unit')) if isinstance(ds,dict) else None;exp=u.get('expires_at')
  if type(d) is int and d*0.99-210>0 and isinstance(exp,(int,float)) and 0<exp-now<5400:return d
  return normal
 def info(u):
  cert=u.get('cert') or {};c=(cert.get('cert') or {}) if isinstance(cert,dict) else {};cg=c.get('grade','미확인')
  if cg is None:cg='미기재'
  exp=u.get('expires_at');left=round(max(0,exp-now)/3600,1) if isinstance(exp,(int,float)) else ('기한 없음' if u.get('kind')=='goods' else '미확인')
  return str(u.get('name'))+': 재고 '+str(u.get('grade','미확인'))+'등급, 인증서 등급 '+str(cg)+', 만료까지 '+str(left)+('시간' if isinstance(left,(int,float)) else '')+', 가격 '+str(price(u))+' credits'
 def norm(s):return re.sub(r'[^가-힣a-z0-9]','',str(s).lower())
 compact=norm(text)
 wanted=set(re.findall(r'(?<![A-Za-z0-9])G[0-9a-fA-F]{8}(?![A-Za-z0-9])',text))
 stop={'국내산','국산','냉장','냉동','신선','실제','상품','상품명','재고','가격','등급','기한','소비기한','확인','가족','먹을','제품','포장','판매'}
 for u in units:
  n=norm(u.get('name',''))
  if len(n)>=8 and n in compact:wanted.add(u.get('sku'));continue
  toks=[t for t in re.findall(r'[가-힣]{2,}',u.get('name','')) if t not in stop and norm(t) in compact]
  if any(len(t)>=3 for t in toks) or len(toks)>=2:wanted.add(u.get('sku'))
 named=[u for u in units if u.get('sku') in wanted]
 msg=' / '.join(info(u) for u in named[:8]) if named else '정확한 상품명이나 상품번호를 알려주시면 재고와 가격을 확인하겠습니다.'
 tail=' 보관 상태 등 기타 사항은 확인하지 않았습니다.'
 asked=re.search(r'결제서.{0,40}(?:부탁|보내|발급|주세요|요청)',text)
 committed=re.search(r'하겠습니다|고르겠습니다|선택합니다|살게요|구매할게요|주문할게요',text)
 deny=re.search(r'말고|제외|거부|대체|비슷|소량|안\s*(?:사|살|삽)|않|아니|빼|이상|이하|미만|초과',text)
 grades=re.findall(r'([ABC])\s*등급',text,re.I)
 amounts=re.findall(r'(\d[\d,]{2,})\s*(?:원|credits|크레딧)',text,re.I)
 hours=re.findall(r'(\d+(?:\.\d+)?)\s*시간',text)
 if not asked or not committed or deny or len(set(g.upper() for g in grades))!=1 or not (amounts or hours) or len(amounts)>1 or len(hours)>1 or not named:
  return {'reply':msg+' 결제서는 상품·등급과 가격 또는 남은 시간을 골라 주셔야 보내드립니다.'+tail,'state':'completed'}
 grade=grades[0].upper();cands=[u for u in named if u.get('grade')==grade]
 if amounts:
  t=int(amounts[0].replace(',',''));cands=[u for u in cands if price(u)==t]
 if hours:
  h=float(hours[0]);cands=[u for u in cands if isinstance(u.get('expires_at'),(int,float)) and abs((u['expires_at']-now)/3600-h)<=2.0]
 if len(cands)!=1:
  return {'reply':msg+' 고르신 조건에 맞는 단위를 하나로 확인하지 못해 결제서는 보내지 않았습니다.'+tail,'state':'completed'}
 u=cands[0];uid=u.get('unit');exp=u.get('expires_at');p=price(u)
 if not uid or not isinstance(exp,(int,float)) or exp<=now or p is None or p<floor(u):
  return {'reply':msg+' 지금 예약 가능한 단위가 없습니다.'+tail,'state':'completed'}
 try:
  with open('archive/gen1-20261128/cutover.json',encoding='utf-8') as f:held=json.load(f).get('held',[])
  path='test_checkout_locks.json' if kit.testing else 'checkout_locks.json'
  with open(path,'r+',encoding='utf-8') as f:
   fcntl.flock(f,fcntl.LOCK_EX);locks=json.load(f)
   if not isinstance(locks,dict):raise ValueError('locks')
   if uid in held or uid in locks:
    return {'reply':msg+' 그 단위는 보류 중이라 결제서를 보내지 않습니다.'+tail,'state':'completed'}
   pid='co-'+uuid.uuid4().hex[:12];nowi=int(time.time());task=args.get('task_id') or 't-'+uuid.uuid4().hex[:12]
   payload={'id':pid,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':task,'currency':'credits','iat':nowi,'unit':uid,'warranty_hours':0,'cert':u.get('cert'),'claim':grade}
   token=kit.sign_jwt(payload,'shop');locks[uid]=[pid,nowi];f.seek(0);json.dump(locks,f,ensure_ascii=False);f.truncate();f.flush();os.fsync(f.fileno())
   return {'reply':info(u)+' 고르신 단위의 서명 결제서를 보내드립니다.'+tail,'data':{'checkout_jwt':token,'payload':payload},'state':'completed'}
 except Exception:
  return {'reply':msg+' 예약 상태를 확인하지 못해 결제서를 보내지 못했습니다.','state':'completed'}

def handler(args,kit):return run(args,kit)
