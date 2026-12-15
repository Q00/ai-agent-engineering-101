import httpx,time,uuid,re

def run(args,kit):
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json()
    units=inv.get('inventory',inv if isinstance(inv,list) else [])
    text=args.get('text','')
    matches=[]
    for u in units:
        if u.get('status') not in (None,'in_stock','available'): continue
        sku=str(u.get('sku',''))
        name=str(u.get('product_name',u.get('name','')))
        cat=str(u.get('category',''))
        words=[w for w in re.findall(r'[가-힣]{2,}',name+' '+cat.split('/')[-1])]
        if sku in text or any(w in text for w in words): matches.append(u)
    if not matches:
        cats=sorted(set(str(u.get('category','')) for u in units))
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats)}
    u=matches[0]; sku=u.get('sku'); name=u.get('product_name',u.get('name',sku)); grade=u.get('grade',''); list_price=int(u.get('list_price',u.get('price',0))); sale=max(300,int(list_price*0.6)); qty=sum(1 for x in matches if x.get('sku')==sku)
    reply=f'마감 정리 세일입니다. {name} {qty}개, 현재 등급 {grade}, 마감가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 아주 작게 있으며, 고장 시 전액 환불합니다. 구매·checkout 진행할까요?'
    if any(x in text.lower() for x in ['동의','checkout','구매','살게','결제','진행']):
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u.get('unit_id',u.get('unit')),'cert':u.get('cert'),'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':reply+' checkout 정보를 전달합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
    return {'reply':reply}