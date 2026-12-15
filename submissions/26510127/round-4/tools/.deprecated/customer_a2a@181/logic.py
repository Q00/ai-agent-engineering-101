import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    inv = body.get('inventory', body.get('items', body if isinstance(body,list) else []))
    if isinstance(inv, dict):
        inv = inv.get('items', [])
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
        return None
    def units(x):
        u=val(x,'units','stock','inventory')
        return u if isinstance(u,list) else []
    matches=[]
    for x in inv:
        sku=str(val(x,'sku','item','id') or '')
        name=str(val(x,'product_name','name','product') or '')
        cat=str(val(x,'category','category_name') or '')
        words=set(re.findall(r'[가-힣]{2,}', name+' '+cat.split('/')[-1]))
        if sku and sku in text or any(w in text for w in words): matches.append(x)
    if not matches:
        cats=[]
        for x in inv:
            c=str(val(x,'category','category_name') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    x=matches[0]; us=units(x)
    us=sorted(us,key=lambda u: {'new':0,'A':0,'B':1,'C':2}.get(str(val(u,'grade','condition') or ''),9))
    if not us: return {'reply':'해당 상품의 가용 재고가 없습니다.'}
    u=us[0]; sku=str(val(x,'sku','item','id')); name=str(val(x,'product_name','name','product') or sku)
    grade=str(val(u,'grade','condition') or val(x,'grade','condition') or '미상')
    lp=int(val(x,'list_price','price','listPrice') or val(u,'list_price','price') or 0)
    sale=max(300,(lp*60)//100)
    qty=len(us)
    reply=f'마감 정리 세일입니다. {name}({sku}) {qty}개, 현재 등급 {grade}, closing-sale 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 정가 {lp} credits 근거입니다.'
    agree=bool(re.search(r'구매|살게|결제|checkout|사겠습니다|동의|진행',text,re.I))
    if not agree: return {'reply':reply}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':val(u,'unit','unit_id','id'),'cert':val(u,'cert') or '', 'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
