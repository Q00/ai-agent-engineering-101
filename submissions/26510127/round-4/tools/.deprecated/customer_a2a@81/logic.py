import httpx, time, uuid, re

def run(args, kit):
    text=args.get('text','')
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    units=inv.get('inventory',inv if isinstance(inv,list) else [])
    rows=[]
    for u in units:
        if u.get('stock',1)<=0: continue
        sku=str(u.get('sku',''))
        name=str(u.get('name',u.get('product_name','')))
        cat=str(u.get('category',''))
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat.split('>')[-1]))
        if sku in text or any(w in text for w in words): rows.append((u,words))
    if not rows:
        cats=[]
        for u in units:
            c=str(u.get('category','')).split('>')[-1]
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 재고 카테고리: '+' · '.join(cats), 'state':'completed'}
    u,_=rows[0]
    list_price=int(u.get('list_price',u.get('price',0)))
    sale=max(300,(list_price*60)//100)
    grade=u.get('grade',u.get('current_grade',''))
    name=u.get('name',u.get('product_name',''))
    qty=int(u.get('stock',u.get('quantity',1)))
    agree=bool(re.search(r'구매|살게|결제|checkout|체크아웃|동의',text,re.I))
    reply=f'마감 정리 세일입니다! {name} {qty}개, 현재 등급 {grade}, 정가 {list_price} credits, 마감가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    if not agree: return {'reply':reply,'state':'input_required'}
    unit=u.get('unit_id',u.get('id'))
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 체크아웃을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
