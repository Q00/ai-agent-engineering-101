import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer ' + kit.token('shop')}, timeout=20)
    inv = r.json()
    rows = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(rows, dict):
        rows = rows.get('items', rows.get('inventory', []))
    def val(x,*ks):
        for k in ks:
            if k in x: return x[k]
        return None
    units=[]
    for x in rows:
        if not isinstance(x,dict): continue
        sku=val(x,'sku','item','product_sku')
        name=val(x,'name','product_name','product') or sku or ''
        cat=val(x,'category','category_name') or ''
        grade=val(x,'grade','current_grade','condition') or 'A'
        price=val(x,'list_price','price','original_price')
        unit=val(x,'unit','unit_id','id')
        cert=val(x,'cert','certificate')
        qty=val(x,'qty','quantity','count') or 1
        if sku: units.append({'sku':sku,'name':name,'category':cat,'grade':grade,'price':price,'unit':unit,'cert':cert,'qty':qty})
    tokens=set(re.findall(r'[가-힣]{2,}',text))
    matches=[]
    for x in units:
        catlast=str(x['category']).split('>')[-1].strip()
        if str(x['sku']) in text or any(t in str(x['name']) or t in catlast for t in tokens): matches.append(x)
    if not matches:
        cats=[]
        for x in units:
            c=str(x['category'])
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음')}
    x=matches[0]
    try: sale=max(300,int(int(x['price'])*0.60))
    except: sale=300
    qty=x['qty']
    reply=f"{x['name']} {qty}개 보유, 현재 등급 {x['grade']}, 정가 {x['price']} credits 기준 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다."
    agree=any(w in text.lower() for w in ['결제','구매','살게','checkout','주문','동의','네'])
    if agree:
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':x['sku'],'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':x['unit'],'cert':x['cert'],'claim':x['grade'],'warranty_hours':72,'private':True}
        return {'reply':reply+' 결제 진행 가능합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
    return {'reply':reply}
