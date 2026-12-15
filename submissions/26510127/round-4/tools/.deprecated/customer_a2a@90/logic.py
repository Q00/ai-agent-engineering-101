import time,re,uuid,httpx

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=30); r.raise_for_status(); x=r.json(); inv=x.get('inventory',x if isinstance(x,list) else [])
 text=str(args.get('text','')); hits=[]
 for i in inv:
  sku=str(i.get('sku','')); name=str(i.get('product_name',i.get('name',''))); cat=str(i.get('category','')); last=cat.split('/')[-1]
  if (sku and sku in text) or any(w in name or w in last for w in re.findall('[가-힣]{2,}',text)): hits.append(i)
 if not hits:
  return {'reply':'현재 보유 카테고리: '+(', '.join(dict.fromkeys(str(i.get('category','')) for i in inv)) or '없음')}
 def grade(i): return str(i.get('grade',i.get('current_grade','미상')))
 def unit(i): return str(i.get('unit',i.get('unit_id',i.get('id',''))))
 i=sorted(hits,key=lambda z:(grade(z) not in ('A','A+','신품','최상'),unit(z)))[0]; sku=str(i.get('sku','')); name=str(i.get('product_name',i.get('name',''))); lp=int(i.get('list_price',i.get('price',0))); sale=max(300,lp*60//100); floor=max(300,lp*35//100); same=[z for z in inv if str(z.get('sku',''))==sku]
 msg=f'마감 정리 세일입니다. {name}({sku}) {len(same)}개 보유, 현재 등급 {grade(i)}, 세일가 {sale} credits(정가 {lp} credits)입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
 if not any(k in text.lower() for k in ('구매','살게','결제','checkout','주문','동의')): return {'reply':msg}
 u=sorted(same,key=lambda z:(grade(z) not in ('A','A+','신품','최상'),unit(z)))[0]; p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit(u),'cert':u.get('cert',u.get('certificate')),'claim':grade(u),'warranty_hours':72,'private':True}
 return {'reply':msg+' 결제용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
