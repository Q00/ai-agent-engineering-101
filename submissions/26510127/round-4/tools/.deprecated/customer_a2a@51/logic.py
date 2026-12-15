import time, uuid, re, httpx

def run(args, kit):
    text = str(args.get('text',''))
    headers={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=20)
    inv=r.json()
    units=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    if isinstance(units,dict):
        units=units.get('units',units.get('items',[]))
    rows=[]
    for u in units:
        if not isinstance(u,dict): continue
        sku=str(u.get('sku',u.get('item','')))
        name=str(u.get('product_name',u.get('name','')))
        cat=str(u.get('category',''))
        grade=str(u.get('grade',u.get('current_grade','')))
        price=u.get('list_price',u.get('price',u.get('msrp',0)))
        try: price=int(price)
        except: price=0
        rows.append((u,sku,name,cat,grade,price))
    def words(s):
        return set(re.findall(r'[가-힣]{2,}',s))
    matches=[]
    for row in rows:
        u,sku,name,cat,grade,lp=row
        last=cat.split('>')[-1].split('/')[-1].strip()
        if sku and sku.lower() in text.lower() or words(name)&words(text) or words(last)&words(text): matches.append(row)
    if not matches:
        cats=[]
        for _,_,_,c,_,_ in rows:
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats) if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    u,sku,name,cat,grade,lp=sorted(matches,key=lambda x:x[4],reverse=True)[0]
    sale=max(300,int(lp*0.60))
    reply=f'마감 정리 세일입니다! {name} {grade}등급, 보유 {sum(1 for x in matches if x[1]==sku)}개, 마감가 {sale} credits(정가 {lp} credits)입니다. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다.'
    agree=bool(re.search(r'구매|살게|살래|결제|checkout|주문|동의|진행',text,re.I))
    if agree:
        unit_id=u.get('unit_id',u.get('unit',u.get('id')))
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit_id,'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
        reply+=' 결제용 체크아웃을 발급했습니다.'
        return {'reply':reply,'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':reply,'state':'input_required'}
