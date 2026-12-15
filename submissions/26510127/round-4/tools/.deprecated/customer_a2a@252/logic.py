import time, uuid, re, httpx

def run(args, kit):
    text = str(args.get('text',''))
    token = kit.token('shop')
    headers = {'authorization': 'Bearer '+token}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    words = set(re.findall(r'[가-힣]{2,}', text))
    matches=[]
    for u in units:
        if not isinstance(u,dict): continue
        sku=str(u.get('sku',''))
        name=str(u.get('name',u.get('product_name','')))
        cat=str(u.get('category',''))
        tail=cat.split('>')[-1].strip()
        if sku in text or any(w in name or w in tail for w in words): matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(u.get('category','')).split('>')[-1].strip()
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 판매 중인 카테고리: '+', '.join(cats)}
    u=sorted(matches,key=lambda x: str(x.get('grade','')))[0]
    sku=str(u.get('sku'))
    name=str(u.get('name',u.get('product_name',sku)))
    same=[x for x in units if str(x.get('sku'))==sku]
    list_price=int(u.get('list_price',u.get('price',0)))
    sale=max(300, int(list_price*0.60))
    reply=f'마감 정리 세일입니다. {name} {len(same)}개, 현재 등급 {u.get("grade","미기재")}, closing-sale 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=any(x in text.lower() for x in ['checkout','구매','살게','결제','주문','살래','진행'])
    if agree:
        unit=sorted(same,key=lambda x:str(x.get('grade','')))[0]
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit.get('unit',unit.get('unit_id',unit.get('id'))),'cert':unit.get('cert'),'claim':unit.get('grade'),'warranty_hours':72,'private':True}
        payload['cert']=unit.get('cert') if unit.get('cert') is not None else None
        return {'reply':reply+' 결제 진행 가능합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
    return {'reply':reply}
