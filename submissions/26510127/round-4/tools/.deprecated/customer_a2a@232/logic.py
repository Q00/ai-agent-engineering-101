import time,re,uuid,httpx

def walk(x):
 if isinstance(x,dict):
  yield x
  for v in x.values(): yield from walk(v)
 elif isinstance(x,list):
  for v in x: yield from walk(v)
def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
 units=[d for d in walk(r.json()) if isinstance(d,dict) and (d.get('sku') or d.get('SKU')) and (d.get('unit') or d.get('unit_id') or d.get('id'))]
 words=set(re.findall(r'[가-힣]{2,}',args.get('text',''))); groups={}
 for u in units: groups.setdefault(str(u.get('sku') or u.get('SKU')),[]).append(u)
 for sku,us in groups.items():
  u=us[0]; name=str(u.get('product_name') or u.get('name') or u.get('product') or ''); cat=str(u.get('category') or '').split('/')[-1]
  if sku in args.get('text','') or words & set(re.findall(r'[가-힣]{2,}',name+' '+cat)):
   us=sorted(us,key=lambda x:{'A+':0,'A':1,'B':2,'C':3}.get(str(x.get('grade') or x.get('claim') or x.get('condition') or ''),9)); u=us[0]; grade=str(u.get('grade') or u.get('claim') or u.get('condition') or '미기재'); lp=int(u.get('list_price') or u.get('price') or u.get('retail_price') or 0); price=max(300,lp*60//100); reply=f'{name} {len(us)}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {price} credits (정가 {lp} credits). 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 나면 판매가 전액 환불합니다.'
   if re.search(r'구매|결제|checkout|체크아웃|살게|동의|진행',args.get('text',''),re.I):
    p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u.get('unit') or u.get('unit_id') or u.get('id'),'cert':u.get('cert'),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply,'data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
   return {'reply':reply,'state':'completed'}
 return {'reply':'현재 보유 카테고리: '+ ' · '.join(str(v[0].get('category') or v[0].get('product_name') or '') for v in groups.values()),'state':'completed'}