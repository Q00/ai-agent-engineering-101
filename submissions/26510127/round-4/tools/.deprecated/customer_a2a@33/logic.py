import time, re, uuid, httpx

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer ' + kit.token('shop')}, timeout=20)
    inv = r.json()
    rows = inv.get('inventory', inv if isinstance(inv, list) else [])
    if isinstance(rows, dict): rows = rows.get('items', rows.get('units', []))
    matches=[]
    for x in rows:
        sku=str(x.get('sku',x.get('item','')))
        name=str(x.get('name',x.get('product_name',x.get('product',''))))
        cat=str(x.get('category',''))
        words=re.findall(r'[가-힣]{2,}', name + ' ' + cat.split('/')[-1])
        if sku and sku in text or any(w in text for w in words): matches.append(x)
    if not matches:
        cats=[]
        for x in rows:
            c=str(x.get('category',''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음')}
    x=matches[0]
    sku=str(x.get('sku',x.get('item',''))); name=str(x.get('name',x.get('product_name',x.get('product',sku))))
    units=x.get('units',[]) or [x]
    unit=sorted(units,key=lambda u: {'A':0,'B':1,'C':2}.get(str(u.get('grade',u.get('claim',''))),9))[0]
    grade=str(unit.get('grade',unit.get('claim',x.get('grade',''))))
    list_price=int(x.get('list_price',x.get('price',unit.get('list_price',unit.get('price',0)))))
    sale=max(300,int(list_price*0.6))
    count=len(units)
    agree=bool(re.search(r'구매|살게|결제|체크아웃|checkout|주문|사고 싶',text))
    reply=f'마감 정리 세일입니다! {name} {count}개, 현재 등급 {grade}, 마감가 {sale} credits(정가 {list_price} credits)입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree: return {'reply':reply}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit.get('unit',unit.get('id')),'cert':unit.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}