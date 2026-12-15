import httpx,time,re,uuid

def run(args, kit):
    text=str(args.get('text',''))
    tok=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+tok},timeout=20)
    r.raise_for_status()
    inv=r.json()
    units=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    if isinstance(units,dict): units=units.get('items',[])
    matches=[]
    for u in units:
        sku=str(u.get('sku',u.get('item','')))
        name=str(u.get('product_name',u.get('name','')))
        cat=str(u.get('category','')).split('/')[-1]
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat))
        if sku and sku in text or any(w in text for w in words): matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(u.get('category','')).split('/')[-1]
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats), 'state':'completed'}
    u=matches[0]
    sku=str(u.get('sku',u.get('item',''))); name=str(u.get('product_name',u.get('name',sku)))
    same=[x for x in units if str(x.get('sku',x.get('item','')))==sku]
    grades={'A+':4,'A':3,'B':2,'C':1}
    unit=sorted(same,key=lambda x:grades.get(str(x.get('grade',x.get('claim',''))),0),reverse=True)[0]
    grade=str(unit.get('grade',unit.get('claim','')))
    list_price=int(u.get('list_price',u.get('price',0)))
    sale=max(300,int(list_price*0.60))
    agreed=None
    d=args.get('data')
    if isinstance(d,dict): agreed=d.get('price')
    low=max(300,int(list_price*0.35))
    checkout=bool(re.search(r'결제|구매|살게|사겠|checkout|주문',text))
    if checkout:
        price=int(agreed) if agreed is not None else sale
        price=max(low,min(sale,price))
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit.get('unit_id',unit.get('id')),'cert':unit.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':f'{name} {len(same)}개, 현재 등급 {grade}, 마감 정리 세일가 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':f'{name} {len(same)}개 보유, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.','state':'completed'}