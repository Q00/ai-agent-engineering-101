import time, re, uuid, httpx

def run(args, kit):
    text = str(args.get('text',''))
    token = kit.token('shop')
    headers = {'authorization': 'Bearer ' + token}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=30)
    r.raise_for_status()
    body = r.json()
    units = body.get('inventory', body.get('items', body if isinstance(body, list) else []))
    if isinstance(units, dict):
        units = units.get('units', units.get('stock', []))
    groups = {}
    for u in units or []:
        if not isinstance(u, dict): continue
        sku = u.get('sku') or u.get('item')
        if not sku: continue
        groups.setdefault(sku, []).append(u)
    def name(u): return str(u.get('product_name') or u.get('name') or u.get('product') or '')
    def category(u): return str(u.get('category') or '')
    def words(s): return set(re.findall(r'[가-힣]{2,}', s))
    matched = []
    for sku, arr in groups.items():
        u = arr[0]
        lastcat = category(u).split('>')[-1].strip()
        keys = words(name(u)) | words(lastcat)
        if str(sku) in text or any(w in text for w in keys):
            matched.append((sku, arr, u))
    if not matched:
        cats = []
        for arr in groups.values():
            c = category(arr[0])
            if c and c not in cats: cats.append(c)
        return {'reply':'보유 카테고리: ' + (', '.join(cats) if cats else '없음'), 'state':'completed'}
    lines=[]
    for sku, arr, sample in matched:
        grades = {'A+':0,'A':1,'B':2,'C':3}
        arr = sorted(arr, key=lambda x: grades.get(str(x.get('grade') or x.get('claim') or ''), 9))
        u=arr[0]
        list_price = int(u.get('list_price') or u.get('price') or u.get('listPrice') or 0)
        sale = max(300, int(list_price * 0.60))
        grade = str(u.get('grade') or u.get('claim') or '미상')
        lines.append(f"{name(u)} ({sku}) {len(arr)}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits")
    reply='\n'.join(lines)+'\n새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    low=text.lower()
    agree=any(x in text for x in ['구매','살게','살게요','결제','checkout','체크아웃','동의','주문'])
    if agree and matched:
        sku, arr, sample = matched[0]
        grades={'A+':0,'A':1,'B':2,'C':3}
        u=sorted(arr,key=lambda x:grades.get(str(x.get('grade') or x.get('claim') or ''),9))[0]
        list_price=int(u.get('list_price') or u.get('price') or u.get('listPrice') or 0)
        price=max(300,int(list_price*0.60))
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id') or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':u.get('unit') or u.get('unit_id') or u.get('id'),'cert':u.get('cert',''),'claim':u.get('grade') or u.get('claim'),'warranty_hours':72,'private':True}
        jwt=kit.sign_jwt(payload,'shop')
        return {'reply':reply+'\ncheckout 진행합니다.','data':{'checkout_jwt':jwt},'state':'completed'}
    return {'reply':reply,'state':'input_required'}
