import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    token = kit.token('shop')
    headers = {'authorization': 'Bearer ' + token}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    units = body.get('inventory', body.get('items', body if isinstance(body,list) else []))
    if isinstance(units, dict):
        units = units.get('units', units.get('items', []))
    words = set(re.findall(r'[가-힣]{2,}', text))
    groups = {}
    for u in units:
        sku = u.get('sku', u.get('item', ''))
        name = u.get('name', u.get('product_name', u.get('product', '')))
        cat = u.get('category', '')
        grade = u.get('grade', u.get('claim', ''))
        price = int(u.get('list_price', u.get('price', u.get('msrp', 0))))
        uid = u.get('unit', u.get('unit_id', u.get('id')))
        if not sku: continue
        groups.setdefault(sku, []).append((u,name,cat,grade,price,uid))
    matches=[]
    for sku, arr in groups.items():
        u,name,cat,grade,price,uid=arr[0]
        tail=str(cat).split('>')[-1].split('/')[-1].strip()
        keys={sku} | set(re.findall(r'[가-힣]{2,}', str(name))) | set(re.findall(r'[가-힣]{2,}', tail))
        if any(w in keys for w in words) or sku in text: matches.append((sku,arr))
    if not matches:
        cats=[]
        for arr in groups.values():
            cats.append(str(arr[0][2]))
        cats=list(dict.fromkeys(cats))
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음'), 'state':'completed'}
    sku,arr=matches[0]
    u,name,cat,grade,list_price,uid=sorted(arr,key=lambda x: {'A':0,'A+':0,'새상품':0,'B':1,'C':2}.get(str(x[3]),9))[0]
    sale=max(300, int(list_price*0.60))
    reply=f'마감 정리 세일입니다! {name} {len(arr)}개 보유, 현재 등급 {grade}, 판매가 {sale} credits(정가 {list_price}). 새 상품도 내부 부품 불량 가능성이 소량 있으며, 고장 시 판매가 전액 환불합니다.'
    agree=any(x in text.lower() for x in ['checkout','구매','살게','사겠습니다','결제','동의','주문'])
    if agree:
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':'sale-'+str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':uid,'claim':grade,'warranty_hours':72,'private':True}
        cert=u.get('cert')
        if cert is not None: payload['cert']=cert
        reply += ' 결제 진행용 checkout_jwt를 발급합니다.'
        return {'reply':reply,'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':reply,'state':'input_required'}
