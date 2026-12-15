import time, uuid, re, httpx

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    rows = body.get('inventory', body if isinstance(body, list) else [])
    if isinstance(rows, dict):
        rows = rows.get('items', rows.get('units', []))
    units = [x for x in rows if isinstance(x, dict) and int(x.get('qty', x.get('quantity', 1)) or 0) > 0]
    def val(x,*ks):
        for k in ks:
            if x.get(k) is not None: return x.get(k)
        return ''
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s)))
    matches=[]
    for u in units:
        sku=str(val(u,'sku','item','product_sku'))
        name=str(val(u,'product_name','name','product'))
        cat=str(val(u,'category','category_name'))
        last=cat.split('>')[-1].split('/')[-1].strip()
        if sku and sku in text or words(name)|words(last) & words(text):
            matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(val(u,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음'), 'state':'completed'}
    agree=bool(re.search(r'(구매|살게|결제|checkout|체크아웃|동의|주문)', text, re.I))
    out=[]
    for u in matches:
        lp=int(val(u,'list_price','price','retail_price') or 0)
        sale=max(300, (lp*60)//100)
        grade=str(val(u,'grade','current_grade','condition') or '미상')
        name=str(val(u,'product_name','name','product'))
        qty=int(val(u,'qty','quantity') or 1)
        out.append(f'{name} {qty}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits(정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
    if not agree:
        return {'reply':' '.join(out), 'state':'input_required'}
    u=sorted(matches,key=lambda x: {'A':0,'B':1,'C':2}.get(str(val(x,'grade','current_grade','condition')).upper(),9))[0]
    lp=int(val(u,'list_price','price','retail_price') or 0)
    price=max(300,(lp*60)//100)
    sku=str(val(u,'sku','item','product_sku'))
    unit=str(val(u,'unit_id','unit','id'))
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':u.get('cert',''),'claim':str(val(u,'grade','current_grade','condition') or ''),'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':'마감 정리 세일 결제를 진행합니다. '+ ' '.join(out), 'data':{'checkout_jwt':jwt}, 'state':'completed'}
