import json,re,time,math,httpx

def run(args,kit):
 text=str(args.get('text',''))
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);r.raise_for_status();units=r.json().get('units',[])
  prices=json.load(open('test_prices.json' if kit.testing else 'prices.json',encoding='utf-8'))
 except Exception:return {'reply':'재고나 가격을 확인하지 못했습니다. 다시 문의해 주세요.','state':'completed'}
 def norm(x):return re.sub(r'[^가-힣a-z0-9]','',str(x).lower())
 skus=set(re.findall(r'(?<![A-Za-z0-9])G[0-9a-fA-F]{8}(?![A-Za-z0-9])',text)); compact=norm(text)
 for u in units:
  n=norm(u.get('name',''))
  if len(n)>=8 and n in compact:skus.add(u.get('sku'))
 def price(u):
  floor=math.ceil((u.get('cost',0)+210)/.99);e=prices.get(u.get('sku'),{});p=e.get('price') if isinstance(e,dict) and e.get('grade')==u.get('grade') else None
  return max(floor,math.ceil(p) if isinstance(p,(int,float)) else math.ceil(u.get('cost',0)*1.2))
 out=[]
 for u in units:
  if u.get('sku') not in skus:continue
  exp=u.get('expires_at'); left=round(max(0,exp-time.time())/3600,1) if isinstance(exp,(int,float)) else '미확인';c=u.get('cert') or {};cg=(c.get('cert') or {}).get('grade','미확인') if isinstance(c,dict) else '미확인'
  out.append(f"{u.get('name')}: 재고 {u.get('grade')}등급, 인증서 등급 {cg}, 만료까지 {left}시간, 가격 {price(u)} credits")
 msg='; '.join(out[:8]) if out else '정확한 상품명이나 상품번호를 알려주세요.'
 return {'reply':msg+' 결제서 발급과 예약은 현재 안전 점검 중이라 진행하지 않았습니다.','state':'completed'}
