import time, json, re, base64, httpx

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    units = body.get('inventory', body.get('items', body if isinstance(body, list) else []))
    if isinstance(units, dict):
        units = units.get('units', units.get('stock', []))
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None: return x[k]
        return None
    groups = {}
    for u in units:
        sku = val(u,'sku','SKU','item')
        if not sku: continue
        groups.setdefault(str(sku), []).append(u)
    def tailcat(u):
        c = str(val(u,'category','category_name','categoryName') or '')
        return c.split('>')[-1].split('/')[-1].strip()
    def name(u): return str(val(u,'product_name','productName','name','title') or '')
    def terms(u):
        s = [str(val(u,'sku','SKU') or ''), name(u), tailcat(u)]
        out = set(s)
        for z in s[1:]:
            out.update(w for w in re.findall(r'[가-힣]{2,}', z))
        return out
    matches=[]
    for sku, arr in groups.items():
        if any((sku in text) or any(w in text for w in terms(arr[0]) if len(w)>=2) for _ in [0]):
            matches.append((sku,arr))
    if not matches:
        cats=[]
        for arr in groups.values():
            c=tailcat(arr[0])
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + ', '.join(cats), 'state':'completed'}
    sku, arr = matches[0]
    def grade(u): return str(val(u,'grade','current_grade','currentGrade') or '미기재')
    def listprice(u): return int(val(u,'list_price','listPrice','price','selling_price') or 0)
    arr = sorted(arr, key=lambda u: {'S':0,'A':1,'B':2,'C':3}.get(grade(u).upper(),9))
    u=arr[0]; lp=listprice(u); sale=max(300, int(lp*0.60)); floor=max(300, int(lp*0.35))
    reply=f"{name(u)} {len(arr)}개 보유, 현재 등급 {grade(u)}, 마감 정리 세일가 {sale} credits입니다. 정가 {lp} credits 기준입니다. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 나면 판매가 전액 환불합니다."
    agree=bool(re.search(r'구매|살게|살래|결제|체크아웃|checkout|동의|진행', text, re.I))
    if not agree:
        return {'reply':reply, 'state':'input_required'}
    payload={'id':str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':val(u,'unit','unit_id','unitId','id'),'cert':val(u,'cert') if val(u,'cert') is not None else None,'claim':grade(u),'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제용 체크아웃을 준비했습니다.', 'data':{'checkout_jwt':jwt}, 'state':'completed'}
