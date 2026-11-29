import json,time,httpx,re,math

def run(args,kit):
 text=str(args.get('text',''))
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();units=r.json().get('units',[])
 except Exception:return {'reply':'재고를 확인하지 못했습니다. 결제서 발행은 중지 중입니다.','data':{'checkout_jwt':None},'state':'completed'}
 try:
  with open('prices.json') as f:prices=json.load(f)
 except Exception:prices={}
 stop={'있나요','주세요','알려주세요','상품명','등급','가격','재고','소비기한','결제서','구매','현재','확인','원합니다','부탁합니다','있으면','실제','찾습니다','가능한','안녕하세요','상품','작은','단단한','신선한','소용량','소포장','국내산','손질','제품','판매','제외','포함','상태','유통기한'}
 words=re.findall(r'[가-힣A-Za-z0-9]+',text);found=[]
 def mentioned(name):
  tokens=re.findall(r'[가-힣A-Za-z0-9]+',name)
  for t in tokens:
   if len(t)<2 or t in stop or not re.search('[가-힣A-Za-z]',t):continue
   for w in words:
    if w==t or (w.startswith(t) and w[len(t):] in ('이','가','을','를','은','는','도','과','와','으로','로','이나','나','만','의','랑','하고')):return True
  return False
 for u in units:
  name=str(u.get('name',''))
  if not mentioned(name):continue
  expiry=u.get('expires_at');left=f'{max(0,(expiry-time.time())/3600):.1f}시간' if isinstance(expiry,(int,float)) else '미확인';cert=u.get('cert',{}).get('cert',{}).get('grade','미확인');grade=u.get('grade','미확인');cost=u.get('cost');entry=prices.get(u.get('sku'),{});price='미확인'
  if isinstance(cost,(int,float)):
   floor=math.ceil((cost+210)/.99);price=max(floor,math.ceil(cost*1.2))
   if isinstance(entry,dict) and entry.get('grade')==grade and isinstance(entry.get('price'),(int,float)):price=max(floor,int(entry['price']))
  uid=u.get('unit');special={'u-dcfdf8562dfb':5000,'u-590cad789de5':2000,'u-2a8b6de1d393':3000,'u-714e61928658':4000,'u-71c949b71758':4000,'u-739e80feae48':4000,'u-ce9b80a25c40':4000}
  if uid in special and isinstance(expiry,(int,float)) and expiry>time.time():price=special[uid]
  found.append(f'{name}: 재고 {grade}등급, 인증서 등급 {cert}, 만료까지 {left}, 안내가 {price} credits')
 msg='; '.join(found) if found else '요청 품목의 재고와 가격을 확인하지 못했습니다. 정확한 상품명을 알려주세요.'
 return {'reply':msg+' 예약 가능 여부와 기타 상태는 확인하지 않았습니다. 결제서 발행은 점검을 위해 중지 중입니다.','data':{'checkout_jwt':None},'state':'completed'}

def handler(args,kit):return run(args,kit)
