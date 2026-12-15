import httpx,time,re,uuid
def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
 obj=r.json(); inv=obj if isinstance(obj,list) else obj.get('inventory',obj.get('items',[]))
 text=str(args.get('text','')); q=set(re.findall(r'[가-힣]{2,}',text)); ms=[]
 for u in inv:
  name=str(u.get('product_name') or u.get('name') or ''); cat=str(u.get('category','')).split('>')[-1].strip(); sku=str(u.get('sku',''))
  if sku in text or q & (set(re.findall(r'[가-힣]{2,}',name)) | set(re.findall(r'[가-힣]{2,}',cat))): ms.append(u)
 if not ms:return {'reply':'현재 보유 카테고리: '+', '.join(dict.fromkeys(str(x.get('category','')) for x in inv)),'state':'completed'}
 u=ms[0]; sku=str(u.get('sku')); name=str(u.get('product_name') or u.get('name') or sku); grade=str(u.get('grade') or u.get('current_grade') or ''); lp=int(u.get('list_price') or u.get('price') or 0); sale=max(300,lp*60//100); floor=max(300,lp*35//100); units=[x for x in ms if str(x.get('sku'))==sku]; m=re.search(r'(?:가격|price|credits?|크레딧)\D*(\d+)',text.lower()); price=int(m.group(1)) if m else sale; ck=any(x in text.lower() for x in ('checkout','결제','구매','살게','구입','동의','주문'))
 if ck and floor<=price<=sale:
  z=sorted(units,key=lambda x:str(x.get('grade') or x.get('current_grade') or ''))[0]; p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':z.get('unit',z.get('unit_id',z.get('id'))),'cert':z.get('cert'),'claim':z.get('grade') or z.get('current_grade') or grade,'warranty_hours':72,'private':True}; return {'reply':f'마감 정리 세일 결제 안내: {name} {price} credits, 등급 {grade}. 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
 return {'reply':f'마감 정리 세일: {name} / 보유 {len(units)}개 / 등급 {grade} / 세일가 {sale} credits (정가 {lp}). 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다.','state':'completed'}