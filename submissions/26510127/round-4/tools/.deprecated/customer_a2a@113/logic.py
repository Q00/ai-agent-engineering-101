import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = units.get('units', units.get('items', []))
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
        return ''
    groups = {}
    for u in units:
        if not isinstance(u,dict): continue
        sku=str(val(u,'sku','item','product_sku'))
        if not sku: continue
        groups.setdefault(sku,[]).append(u)
    def keywords(u):
        name=str(val(u,'product_name','name','title'))
        cat=str(val(u,'category','category_name'))
        out=[sku for sku in []]
        out += re.findall(r'[가-힣]{2,}',name)
        out += re.findall(r'[가-힣]{2,}',cat.split('>')[-1].split('/')[-1])
        return set(out)
    matched=[]
    for sku, us in groups.items():
        for u in us:
            name=str(val(u,'product_name','name','title'))
            if sku in text or any(k in text for k in keywords(u)):
                matched.append((sku,u)); break
    if not matched:
        cats=[]
        for us in groups.values():
            for u in us:
                c=str(val(u,'category','category_name'))
                if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음')}
    sku,u=matched[0]
    us=groups[sku]
    rank={'A+':5,'A':4,'B':3,'C':2,'D':1}
    us=sorted(us,key=lambda x:rank.get(str(val(x,'grade','claim')),0),reverse=True)
    unit=us[0]
    name=str(val(unit,'product_name','name','title'))
    grade=str(val(unit,'grade','claim','current_grade'))
    list_price=int(val(unit,'list_price','price','original_price') or 0)
    sale=max(300, int(list_price*0.60))
    low=max(300, int(list_price*0.35))
    agree=bool(re.search(r'(구매|결제|살게|살게요|checkout|체크아웃|동의|진행)',text,re.I))
    if agree:
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':val(unit,'unit','unit_id','id'),'cert':unit.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':f'{name} {len(us)}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 결제를 진행할게요!','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':f'{name} {len(us)}개 보유, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits입니다(정가 {list_price} credits 기준). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 마감 정리 세일이라 결제 전 문의하시면 최저 {low} credits까지 가능합니다.'}