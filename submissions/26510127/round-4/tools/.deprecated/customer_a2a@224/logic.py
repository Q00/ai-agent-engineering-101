import json,time,re,uuid,httpx

def run(args,kit):
    text=args.get('text','')
    token=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+token},timeout=20)
    inv=r.json()
    units=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    if isinstance(units,dict):
        units=[dict(v,sku=k) if isinstance(v,dict) else {'sku':k,'units':v} for k,v in units.items()]
    rows=[]
    for x in units:
        if not isinstance(x,dict): continue
        sku=x.get('sku') or x.get('item')
        name=x.get('product_name') or x.get('name') or x.get('product') or sku
        category=x.get('category','')
        grade=x.get('grade') or x.get('current_grade') or x.get('claim') or '정상'
        price=x.get('list_price') or x.get('price') or x.get('listPrice')
        us=x.get('units') or x.get('stock') or x.get('quantity')
        if isinstance(us,int): us=[{'unit':str(i+1),'grade':grade} for i in range(us)]
        if isinstance(us,dict): us=[us]
        if not isinstance(us,list): us=[]
        words=[w for w in re.findall(r'[가-힣]{2,}',str(name)+' '+str(category).split('/')[-1])]
        if sku and (str(sku) in text or any(w in text for w in words)):
            rows.append((sku,name,category,grade,price,us,x))
    def line(r):
        sku,name,cat,g,p,u,x=r
        return f'{name} {len(u)}개, 등급 {g}, 마감 정리 세일가 {max(300,int(p*0.6))} credits (정가 {p} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=any(k in text for k in ['구매','살게','결제','checkout','주문','동의','살래'])
    if not rows:
        cats=[]
        for x in units:
            if isinstance(x,dict):
                c=x.get('category') or x.get('product_name') or x.get('name')
                if c and c not in cats: cats.append(c)
        return {'reply':'현재 재고 카테고리: '+', '.join(cats), 'state':'completed'}
    if agree:
        sku,name,cat,g,p,us,x=rows[0]
        unit=sorted(us,key=lambda z: str(z.get('grade','')))[0]
        uid=unit.get('unit_id') or unit.get('unit') or unit.get('id')
        cert=unit.get('cert')
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':max(300,int(p*0.6)),'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':uid,'cert':cert,'claim':unit.get('grade',g),'warranty_hours':72,'private':True}
        return {'reply':line(rows[0])+' 결제 진행 가능합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':'마감 정리 세일입니다. '+' '.join(line(r) for r in rows),'state':'completed'}
