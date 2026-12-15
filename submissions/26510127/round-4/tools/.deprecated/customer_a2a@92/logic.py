import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    token = kit.token('shop')
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+token}, timeout=20)
    r.raise_for_status()
    raw = r.json()
    items = raw.get('inventory', raw.get('items', raw if isinstance(raw,list) else []))
    if isinstance(items, dict): items = list(items.values())
    def units(x): return x.get('units', x.get('stock', [])) or []
    def val(u,k,d=None): return u.get(k,d) if isinstance(u,dict) else d
    matched=[]
    for x in items:
        sku=str(x.get('sku', x.get('item','')))
        name=str(x.get('name', x.get('product_name', '')))
        cat=str(x.get('category',''))
        last=cat.split('>')[-1].split('/')[-1].strip()
        words=set(re.findall(r'[가-힣]{2,}', name+' '+last))
        if sku and sku in text or any(w in text for w in words): matched.append(x)
    if not matched:
        cats=[]
        for x in items:
            c=str(x.get('category','')).split('>')[-1].split('/')[-1].strip()
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats), 'state':'completed'}
    x=matched[0]
    sku=str(x.get('sku',x.get('item','')))
    name=str(x.get('name',x.get('product_name',sku)))
    us=units(x)
    if not us: return {'reply':'해당 상품은 현재 품절입니다.', 'state':'completed'}
    rank={'A+':4,'A':3,'B':2,'C':1}
    u=sorted(us,key=lambda z:rank.get(str(z.get('grade',z.get('claim',''))),0),reverse=True)[0]
    qty=len(us)
    grade=str(u.get('grade',u.get('claim','미정')))
    lp=int(x.get('list_price',x.get('price',u.get('list_price',0))))
    sale=max(300,int(lp*0.60))
    floor=max(300,int(lp*0.35))
    reply=f'마감 정리 세일입니다! {name} ({sku}) {qty}개, 등급 {grade}, 마감 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=bool(re.search(r'(구매|살게|결제|checkout|체크아웃|주문|동의|살래|주세요)',text,re.I))
    if not agree: return {'reply':reply,'state':'completed'}
    nums=re.findall(r'\d+',text)
    price=sale
    if nums:
        n=int(nums[-1])
        if floor <= n <= sale: price=n
    payload={'id':'checkout_'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':int(price),'task':'sale_'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u.get('unit',u.get('id')),'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+f' 결제 금액은 {price} credits입니다. checkout_jwt를 전달합니다.','data':{'checkout_jwt':jwt},'state':'completed'}
