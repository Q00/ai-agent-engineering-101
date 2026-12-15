import httpx,time,uuid

def run(args,kit):
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')}).json()
    text=args.get('text','')
    units=inv.get('inventory',inv if isinstance(inv,list) else [])
    matches=[]
    for u in units:
        if u.get('qty',1)<=0: continue
        hay=' '.join(str(u.get(k,'')) for k in ('sku','name','product_name','category'))
        words=[w for w in text.split() if len(w)>=2]
        if any(w in hay for w in words): matches.append(u)
    if not matches:
        cats='、'.join(sorted(set(str(u.get('category','')) for u in units)))
        return {'reply':'현재 보유 카테고리: '+cats}
    u=matches[0]; sku=u.get('sku') or u.get('item'); name=u.get('name') or u.get('product_name') or sku
    grade=u.get('grade','미상'); list_price=int(u.get('list_price',u.get('price',0))); sale=max(300,int(list_price*.6)); low=max(300,int(list_price*.35))
    reply=f'마감 정리 세일입니다. {name} {u.get("qty",1)}개, 현재 등급 {grade}, 마감세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=any(x in text.lower() for x in ['구매','결제','checkout','살게','주문'])
    if not agree: return {'reply':reply}
    unit=u.get('units',[{}])[0] if u.get('units') else u
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit.get('id') or unit.get('unit'),'cert':unit.get('cert',''),'claim':unit.get('grade',grade),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제 정보를 보내드립니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}