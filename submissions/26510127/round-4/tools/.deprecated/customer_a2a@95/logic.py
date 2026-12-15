import time,re,httpx

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    raw=r.json()
    inv=raw.get('inventory',raw.get('items',raw if isinstance(raw,list) else []))
    if isinstance(inv,dict): inv=inv.get('items',[])
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return ''
    hits=[]
    for x in inv:
        sku=str(val(x,'sku','item','product_sku'))
        name=str(val(x,'name','product_name','title'))
        cat=str(val(x,'category','category_name'))
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat.split('>')[-1]))
        if sku and sku in text or any(w in text for w in words): hits.append(x)
    if not hits:
        cats=[]
        for x in inv:
            c=str(val(x,'category','category_name'))
            if c and c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    x=hits[0]
    sku=str(val(x,'sku','item','product_sku')); name=str(val(x,'name','product_name','title'))
    units=val(x,'units','stock','quantity','qty'); units=units if isinstance(units,int) else len(x.get('units',[])) if isinstance(x,dict) and isinstance(x.get('units'),list) else 1
    grade=str(val(x,'grade','current_grade','claim'))
    listp=val(x,'list_price','price','list'); listp=int(listp or 0); sale=max(300,int(listp*.6))
    reply=f'마감 정리 세일입니다: {name} {units}개, 현재 등급 {grade}, closing-sale 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=bool(re.search(r'(구매|결제|checkout|살게|사겠습니다|동의)',text,re.I))
    if not agree:return {'reply':reply}
    arr=x.get('units',[]) if isinstance(x,dict) else []
    unit=sorted(arr,key=lambda u: str(val(u,'grade','current_grade')),reverse=True)[0] if arr else x
    uid=str(val(unit,'unit','unit_id','id')); cert=unit.get('cert') if isinstance(unit,dict) and 'cert' in unit else None
    p={'id':f'{kit.name}-{time.time_ns()}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'sale-{time.time_ns()}','currency':'credits','iat':int(time.time()),'unit':uid,'cert':cert,'claim':str(val(unit,'grade','current_grade')) or grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}