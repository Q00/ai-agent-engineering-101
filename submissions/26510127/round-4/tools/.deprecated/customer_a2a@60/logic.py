import httpx, time, re

def run(args, kit):
    text = str(args.get('text',''))
    tok = kit.token('shop')
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+tok}, timeout=20)
    r.raise_for_status()
    raw = r.json()
    inv = raw.get('inventory', raw.get('items', raw if isinstance(raw,list) else []))
    if isinstance(inv, dict): inv = inv.get('items', [])
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return ''
    def words(s):
        s=str(s); return set(re.findall(r'[가-힣]{2,}',s))
    ask=words(text)
    matches=[]
    for x in inv:
        sku=str(val(x,'sku','item','product_sku'))
        name=str(val(x,'name','product_name','title'))
        cat=str(val(x,'category','category_name'))
        tail=cat.split('>')[-1].split('/')[-1].strip()
        if sku in text or ask & (words(name)|words(tail)):
            matches.append(x)
    agree=any(z in text.lower() for z in ['구매','살게','결제','checkout','체크아웃','동의','주문'])
    if not matches:
        cats=[]
        for x in inv:
            c=str(val(x,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    x=matches[0]
    sku=str(val(x,'sku','item','product_sku')); name=str(val(x,'name','product_name','title'))
    units=val(x,'units','stock_units','inventory')
    if isinstance(units,int): n=units; us=[]
    elif isinstance(units,list): n=len(units); us=units
    else: n=int(val(x,'qty','quantity','count') or 0); us=[]
    grade=str(val(x,'grade','current_grade','condition') or '미상')
    if us:
        us=sorted(us,key=lambda u: str(val(u,'grade','current_grade','condition')), reverse=True); u=us[0]
        unit=str(val(u,'unit','unit_id','id')); cert=val(u,'cert','certificate'); grade=str(val(u,'grade','current_grade','condition') or grade)
    else: u=x; unit=str(val(x,'unit','unit_id','unit_id')); cert=val(x,'cert','certificate')
    lp=int(val(x,'list_price','price','list') or 0); price=max(300,(lp*60)//100)
    reply=f'{name} {n}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if agree and unit:
        payload={'id':str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':reply+' 결제용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
    return {'reply':reply}
