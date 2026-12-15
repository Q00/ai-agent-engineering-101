import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text') or '')
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15)
    r.raise_for_status()
    body = r.json()
    units = body.get('inventory', body.get('items', body if isinstance(body, list) else []))
    if isinstance(units, dict):
        units = units.get('units', units.get('items', []))
    def val(u, *ks):
        for k in ks:
            if u.get(k) is not None: return u.get(k)
        return ''
    groups = {}
    for u in units:
        sku = str(val(u,'sku','item','product_sku'))
        if not sku: continue
        name = str(val(u,'product_name','name','title'))
        cat = str(val(u,'category','category_name'))
        grade = str(val(u,'grade','claim','condition'))
        lp = val(u,'list_price','price','msrp')
        try: lp = int(lp)
        except: continue
        groups.setdefault(sku, []).append((u,name,cat,grade,lp))
    def tokens(s):
        return set(re.findall(r'[가-힣]{2,}', s))
    qtok = tokens(text)
    matches=[]
    for sku, arr in groups.items():
        u,n,c,g,p = arr[0]
        if sku in text or qtok.intersection(tokens(n)) or qtok.intersection(tokens(c.split('>')[-1])):
            matches.append((sku,arr))
    if not matches:
        cats=[]
        for arr in groups.values():
            c=arr[0][2]
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + ', '.join(cats), 'state':'completed'}
    sku, arr = matches[0]
    u,n,c,g,p = sorted(arr, key=lambda x: {'A':0,'B':1,'C':2}.get(x[3],9))[0]
    sale=max(300, int(p*0.60))
    agree=bool(re.search(r'(구매|살게|결제|체크아웃|checkout|진행|동의|네|예)', text, re.I))
    reply=f'{n} {len(arr)}개 보유, 현재 등급 {g}, 정가 {p} credits 기준 마감 정리 세일가는 {sale} credits입니다. 새 상품이어도 내부 부품에 작은 불량 가능성이 있으며, 고장 시 전액 환불합니다.'
    if agree:
        unit_id=val(u,'unit_id','id','unit')
        cert=u.get('cert')
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit_id,'cert':cert,'claim':g,'warranty_hours':72,'private':True}
        if cert is None: payload.pop('cert')
        return {'reply':reply+' 결제용 체크아웃을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':reply+' 구매 또는 결제 의사를 말씀해 주시면 체크아웃을 발급하겠습니다.','state':'input_required'}
