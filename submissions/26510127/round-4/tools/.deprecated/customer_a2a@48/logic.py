import json,time,re,httpx

def run(args,kit):
    text=str(args.get('text',''))
    headers={'authorization':'Bearer '+kit.token('shop')}
    inv=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=20).json()
    units=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    def val(x,*keys):
        for k in keys:
            if k in x:return x[k]
        return None
    matches=[]
    for u in units:
        status=val(u,'status','state')
        if status not in (None,'in_stock','available','stocked'): continue
        sku=str(val(u,'sku','item','product_sku') or '')
        name=str(val(u,'name','product_name','product') or '')
        cat=str(val(u,'category','category_name') or '')
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat.split('/')[-1]))
        if sku in text or any(w in text for w in words): matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=val(u,'category','category_name')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats) if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    u=sorted(matches,key=lambda x:{'A':0,'B':1,'C':2}.get(str(val(x,'grade','claim') or 'C'),9))[0]
    sku=val(u,'sku','item','product_sku'); name=val(u,'name','product_name','product'); grade=val(u,'grade','claim') or '미기재'
    list_price=int(val(u,'list_price','price','msrp') or 0)
    sale=max(300,int(list_price*.6))
    count=sum(1 for x in matches if val(x,'sku','item','product_sku')==sku)
    reply=f'{name} {count}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    wants=bool(re.search(r'구매|결제|checkout|살게|사고\s*싶|주문|사겠습니다|살래',text,re.I))
    if wants:
        unit=val(u,'unit','unit_id','id'); now=int(time.time())
        payload={'id':f'{kit.name}-{now}-{unit}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'{kit.name}-sale-{now}-{unit}','currency':'credits','iat':now,'unit':unit,'claim':grade,'warranty_hours':72,'private':True}
        if u.get('cert') is not None: payload['cert']=u['cert']
        return {'reply':reply+' 결제용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':reply,'state':'completed'}