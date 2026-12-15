import httpx,time,re,uuid

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20);r.raise_for_status(); b=r.json()
 def arr(x):
  if isinstance(x,list): return [z for z in x if isinstance(z,dict)]
  if isinstance(x,dict):
   for k in ('inventory','items','units','products','data'):
    if k in x:
     z=arr(x[k])
     if z:return z
   return [x]
  return []
 def g(u,*ks):
  for k in ks:
   if u.get(k) is not None:return u[k]
  return ''
 units=arr(b); q=str(args.get('text','')); qw=set(re.findall(r'[가-힣]{2,}',q)); ms=[]
 for u in units:
  sku=str(g(u,'sku','item','product_sku')); name=str(g(u,'product_name','name','title')); cat=str(g(u,'category','category_name','product_category'))
  if (sku and sku in q) or (qw & (set(re.findall(r'[가-힣]{2,}',name))|set(re.findall(r'[가-힣]{2,}',cat)))): ms.append(u)
 if not ms:
  cats=list(dict.fromkeys(str(g(u,'category','category_name','product_category')) for u in units if g(u,'category','category_name','product_category')))
  return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
 u0=ms[0]; sku=str(g(u0,'sku','item','product_sku')); same=[z for z in units if str(g(z,'sku','item','product_sku'))==sku]; same.sort(key=lambda z:{'A':0,'B':1,'C':2,'D':3}.get(str(g(z,'grade','claim','condition')).upper(),9)); u=same[0]
 name=str(g(u,'product_name','name','title') or sku); grade=str(g(u,'grade','claim','condition') or '미상'); lp=int(g(u,'list_price','price','msrp') or 0); sale=max(300,int(lp*.6)); rep=f'마감 정리 세일입니다! {name} {len(same)}개 보유, 등급 {grade}, 판매가 {sale} credits(정가 {lp} credits)입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 나면 판매가 전액 환불합니다.'
 if not re.search(r'구매|살게|결제|checkout|체크아웃|동의|주세요|보내',q,re.I):return {'reply':rep+' 구매 원하시면 말씀해주세요.'}
 unit=str(g(u,'unit_id','unit','id')); p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit,'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
 return {'reply':rep+' 결제용 checkout을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
