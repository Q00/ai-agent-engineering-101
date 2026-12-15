import time,re,uuid,httpx

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=30)
    raw=r.json(); rows=raw.get('inventory',raw if isinstance(raw,list) else []) if isinstance(raw,dict) else raw
    units=[]
    def walk(x):
        if isinstance(x,dict):
            if any(k in x for k in ('sku','item')) and any(k in x for k in ('unit_id','unit','id')): units.append(x)
            for v in x.values(): walk(v)
        elif isinstance(x,list):
            for v in x: walk(v)
    walk(rows)
    def g(u,*ks):
        for k in ks:
            if u.get(k) is not None:return u[k]
        return ''
    def kw(s): return set(re.findall(r'[가-힣]{2,}',str(s)))
    matched=[]
    for u in units:
        sku=str(g(u,'sku','item')); name=str(g(u,'product_name','name','product')); cat=str(g(u,'category','categories'))
        last=cat.split('>')[-1].strip()
        if (sku and sku in text) or bool((kw(name)|kw(last))&kw(text)): matched.append(u)
    if not matched:
        cats=[]
        for u in units:
            c=str(g(u,'category','categories'))
            if c and c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) or '없음')}
    u=matched[0]; sku=str(g(u,'sku','item')); name=str(g(u,'product_name','name','product')); grade=str(g(u,'grade','current_grade','claim') or '미지정'); lp=int(g(u,'list_price','price','list') or 0); price=max(300,lp*60//100)
    reply=f'마감 정리 세일입니다! {name} {len(matched)}개, 현재 등급 {grade}, 마감가 {price} credits(정가 {lp} credits)입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not re.search(r'구매|살게|사겠습니다|checkout|결제|진행',text,re.I):return {'reply':reply}
    unit=str(g(u,'unit_id','unit','id')); cert=g(u,'cert','certificate')
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}