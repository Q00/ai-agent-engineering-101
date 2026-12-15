import httpx, time, re, uuid

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status(); body=r.json()
    units=body.get('inventory',body.get('items',body if isinstance(body,list) else []))
    if isinstance(units,dict): units=units.get('units',units.get('items',[]))
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return None
    matched=[]
    for u in units:
        sku=val(u,'sku','item','product_sku'); name=str(val(u,'name','product_name','title') or ''); cat=str(val(u,'category','category_name') or '')
        words=re.findall(r'[가-힣]{2,}',name+' '+cat.split('/')[-1])
        if sku and (str(sku) in text or any(w in text for w in words)): matched.append(u)
    if not matched:
        cats=[]
        for u in units:
            c=val(u,'category','category_name')
            if c and str(c) not in cats: cats.append(str(c))
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    def rank(u): return {'A':0,'B':1,'C':2}.get(str(val(u,'grade','condition') or 'Z'),9)
    u=sorted(matched,key=rank)[0]; sku=str(val(u,'sku','item','product_sku')); name=str(val(u,'name','product_name','title') or sku); grade=str(val(u,'grade','condition') or '미상'); qty=sum(1 for x in matched if str(val(x,'sku','item','product_sku'))==sku); price=max(300,int(float(val(u,'list_price','price','listPrice'))*0.60))
    reply=f'{name} {qty}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다.'
    if not re.search(r'(구매|결제|checkout|체크아웃|살게|사겠습니다|진행|동의)',text,re.I): return {'reply':reply}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':val(u,'unit','unit_id','id'),'cert':val(u,'cert') or '','claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제 진행 가능합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
