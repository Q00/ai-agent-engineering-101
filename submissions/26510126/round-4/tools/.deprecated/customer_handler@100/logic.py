import json,time,httpx,re,math

def run(args,kit):
 text=str(args.get('text',''));now=time.time()
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);r.raise_for_status();units=r.json().get('units',[])
  with open('test_prices.json' if kit.testing else 'prices.json',encoding='utf-8') as f:prices=json.load(f)
 except Exception:
  return {'reply':'재고나 가격을 확인하지 못했습니다. 다시 문의해 주세요.','state':'completed'}
 def norm(s):return re.sub(r'[^가-힣a-z0-9]','',str(s).lower())
 compact=norm(text);wanted=set(re.findall(r'(?<![A-Za-z0-9])G[0-9a-fA-F]{8}(?![A-Za-z0-9])',text))
 for u in units:
  name=norm(u.get('name',''))
  if len(name)>=8 and name in compact:wanted.add(u.get('sku'))
 if not wanted:
  stop={'국내산','냉장','냉동','손질','상품','상품명','재고','가격','등급','가족','실제','먹을','기한','소비기한','판매','확인','제품','포장','가정용','신선','국산'}
  for u in units:
   tokens=[t for t in re.findall(r'[가-힣]{2,}',u.get('name','')) if t not in stop]
   if any(norm(t) in compact for t in tokens):wanted.add(u.get('sku'))
 def price(u):
  cost=u.get('cost');entry=prices.get(u.get('sku'),{});grade=u.get('grade')
  if not isinstance(cost,(int,float)):return '미확인'
  floor=math.ceil((cost+210)/.99);p=entry.get('price') if isinstance(entry,dict) and entry.get('grade')==grade else None
  discounts=prices.get('_urgent_units',{});d=discounts.get(u.get('unit')) if isinstance(discounts,dict) else None;exp=u.get('expires_at')
  if type(d) is int and d*99>21000 and isinstance(exp,(int,float)) and 0<exp-now<5400:return d
  return max(floor,math.ceil(p) if isinstance(p,(int,float)) else math.ceil(cost*1.2))
 def info(u):
  cert=u.get('cert') or {}
  c=(cert.get('cert') or {}) if isinstance(cert,dict) else {}
  cg=c.get('grade','미확인')
  if cg is None:cg='미기재'
  exp=u.get('expires_at');left=round(max(0,exp-now)/3600,1) if isinstance(exp,(int,float)) else ('기한 없음' if u.get('kind')=='goods' and exp is None else '미확인')
  unit='시간' if isinstance(left,(int,float)) else ''
  return str(u.get('name'))+', 재고 '+str(u.get('grade','미확인'))+'등급, 인증서 등급 '+str(cg)+', 만료까지 '+str(left)+unit+', 가격 '+str(price(u))+' credits'
 named=[u for u in units if u.get('sku') in wanted]
 msg=' / '.join(info(u) for u in named[:8]) if named else '정확한 상품명이나 상품번호를 알려주시면 재고와 가격을 확인하겠습니다.'
 return {'reply':msg+' 지금은 결제서와 예약을 만들지 않고 안내만 드립니다. 보관 상태 등 기타 사항은 확인하지 않았습니다.','state':'completed'}

def handler(args,kit):return run(args,kit)
