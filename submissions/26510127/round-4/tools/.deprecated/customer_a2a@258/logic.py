import httpx,time,re,uuid

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    inv=r.json()
    units=inv.get('inventory',inv if isinstance(inv,list) else [])
    if isinstance(units,dict): units=units.get('items',units.get('units',[]))
    def val(u,*ks):
        for k in ks:
            if k in u and u[k] is not None:return u[k]
        return ''
    matched=[]
    cats=set()
    for u in units:
        sku=str(val(u,'sku','item'))
        name=str(val(u,'product_name','name','title'))
        cat=str(val(u,'category','category_name'))
        cats.add(cat or '기타')
        words=[sku,name,cat]
        tail=cat.split('>')[-1].strip() if cat else ''
        words += re.findall(r'[가-힣]{2,}',name+' '+tail)
        if any(w and w in text for w in words): matched.append(u)
    if not matched:
        return {'reply':'현재 보유 카테고리: '+', '.join(sorted(cats)),'state':'completed'}
    sku=str(val(matched[0],'sku','item')); same=[u for u in matched if str(val(u,'sku','item'))==sku]
    same.sort(key=lambda u: {'A':0,'B':1,'C':2}.get(str(val(u,'grade','current_grade')),9))
    u=same[0]; name=str(val(u,'product_name','name','title')); grade=str(val(u,'grade','current_grade')); qty=len(same)
    listp=int(val(u,'list_price','price','original_price') or 0); sale=max(300,(listp*60)//100) if listp else 300
    agree=any(x in text for x in ['구매','살게','결제','checkout','주문','동의','사겠습니다'])
    base=f'{name} {qty}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree:return {'reply':base,'state':'input_required'}
    unit=str(val(u,'unit','unit_id','id')); cert=val(u,'cert','certificate'); now=int(time.time())
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':now,'unit':unit,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':base+' 결제 정보를 전달합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}