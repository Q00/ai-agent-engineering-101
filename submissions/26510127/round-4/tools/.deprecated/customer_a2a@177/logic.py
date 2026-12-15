import httpx,time,re

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status(); body=r.json(); units=body.get('inventory',body if isinstance(body,list) else [])
    if isinstance(units,dict): units=units.get('items',units.get('units',[]))
    def v(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return None
    def rank(g): return {'new':5,'A':4,'B':3,'C':2,'D':1}.get(str(g),0)
    matched=[]
    for u in units:
        sku=str(v(u,'sku','item','product_sku') or '')
        name=str(v(u,'product_name','name','product') or '')
        cat=str(v(u,'category','category_name') or '').split('/')[-1]
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat))
        if sku in text or any(w in text for w in words): matched.append(u)
    if not matched:
        cats=[]
        for u in units:
            c=str(v(u,'category','category_name') or '')
            if c and c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    sku=str(v(matched[0],'sku','item','product_sku') or '')
    same=[u for u in matched if str(v(u,'sku','item','product_sku') or '')==sku]
    unit=max(same,key=lambda x:rank(v(x,'grade','current_grade','claim')))
    name=str(v(unit,'product_name','name','product') or sku); grade=str(v(unit,'grade','current_grade','claim') or '미상')
    list_price=int(v(unit,'list_price','price','list') or 0); price=max(300,int(list_price*.6))
    reply=f'{name} {len(same)}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {price} credits입니다. 정가 {list_price} credits 기준입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not re.search(r'구매|살게|살께|결제|주문|checkout|동의|진행',text,re.I): return {'reply':reply}
    now=int(time.time()); payload={'id':f'{kit.name}-{now}-checkout','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':f'{kit.name}-{sku}-{now}','currency':'credits','iat':now,'unit':v(unit,'unit_id','unit','id'),'cert':v(unit,'cert'),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply,'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
