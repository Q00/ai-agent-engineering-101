import httpx,time,re,uuid

def run(args,kit):
    text=args.get('text','')
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    units=inv.get('items',inv.get('inventory',[]))
    matches=[]
    for u in units:
        name=str(u.get('name',u.get('product_name',''))); sku=str(u.get('sku','')); cat=str(u.get('category',''))
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat.split('/')[-1]))
        if sku in text or any(w in text for w in words): matches.append(u)
    if not matches:
        cats=' '.join(sorted(set(str(u.get('category','')) for u in units)))
        return {'reply':'현재 보유 카테고리: '+cats,'state':'completed'}
    u=sorted(matches,key=lambda x:str(x.get('grade','')))[0]
    sku=u.get('sku'); name=u.get('name',u.get('product_name',sku)); grade=u.get('grade',''); unitsku=[x for x in units if x.get('sku')==sku]
    listp=int(u.get('list_price',u.get('price',0))); price=max(300,int(listp*.6)); unit=sorted(unitsku,key=lambda x:str(x.get('grade','')))[0]
    reply=f'마감 정리 세일입니다. {name} {len(unitsku)}개, 현재 등급 {grade}, 마감세일 가격 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if any(x in text for x in ['결제','구매','살게','checkout','주문']):
        p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit.get('unit_id',unit.get('id')),'cert':unit.get('cert'),'claim':unit.get('grade',grade),'warranty_hours':72,'private':True}
        return {'reply':reply+' 결제 정보를 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
    return {'reply':reply,'state':'input_required'}
