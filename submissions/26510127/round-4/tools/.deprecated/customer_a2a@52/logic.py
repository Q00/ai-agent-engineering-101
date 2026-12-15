import httpx,re,time,uuid

def run(args,kit):
 t=args.get('text',''); inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')}).json(); us=inv.get('inventory',inv if isinstance(inv,list) else [])
 def g(u,*k,d=''):
  return next((u[x] for x in k if x in u),d)
 ws=set(re.findall(r'[가-힣]{2,}',t)); ms=[]
 for u in us:
  n=str(g(u,'product_name','name')); c=str(g(u,'category')); s=str(g(u,'sku','SKU'))
  if s.lower() in t.lower() or ws & (set(re.findall(r'[가-힣]{2,}',n))|set(re.findall(r'[가-힣]{2,}',c.split('/')[-1]))): ms.append(u)
 if not ms:
  return {'reply':'현재 판매 중인 카테고리: '+', '.join(dict.fromkeys(str(g(u,'category',d='미분류')) for u in us))}
 agree=any(x in t.lower() for x in ['구매','살게','결제','checkout','체크아웃','동의','주세요'])
 u=sorted(ms,key=lambda x:({'A+':0,'A':1,'B':2,'C':3}.get(str(g(x,'grade','current_grade')),9)))[0]; sku=str(g(u,'sku','SKU')); lp=int(g(u,'list_price','price',d=0)); p=max(300,lp*60//100); gr=str(g(u,'grade','current_grade',d='미상')); n=str(g(u,'product_name','name',d=sku)); out=f'{n} {sum(str(g(x,"sku","SKU"))==sku for x in ms)}개, 현재 등급 {gr}, 마감 정리 세일가 {p} credits (정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
 if agree:
  z={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':g(u,'unit','unit_id','id'),'cert':g(u,'cert'),'claim':gr,'warranty_hours':72,'private':True}; return {'reply':out,'data':{'checkout_jwt':kit.sign_jwt(z,'shop')}}
 return {'reply':out+' 원하시는 상품과 수량을 말씀해 주세요.'}