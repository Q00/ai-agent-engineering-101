import httpx, time, re, uuid


def _items(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units'):
            if isinstance(obj.get(k), list): return obj[k]
    return []


def _s(x): return str(x or '')


def _grade_rank(x):
    return {'new':5,'새상품':5,'a':4,'A':4,'b':3,'B':3,'c':2,'C':2}.get(x,1)


def run(args, kit):
    text = _s(args.get('text'))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    r.raise_for_status()
    raw = r.json()
    inv = _items(raw)
    grouped = {}
    cats = set()
    for u in inv:
        if not isinstance(u, dict): continue
        sku = _s(u.get('sku') or u.get('item') or u.get('product_sku'))
        if not sku: continue
        name = _s(u.get('product_name') or u.get('name') or u.get('product') or sku)
        cat = _s(u.get('category') or u.get('category_name'))
        grade = u.get('grade') or u.get('current_grade') or 'unknown'
        lp = u.get('list_price') or u.get('price') or u.get('msrp')
        if lp is None: continue
        unit = _s(u.get('unit') or u.get('unit_id') or u.get('id'))
        grouped.setdefault(sku, []).append({'raw':u,'sku':sku,'name':name,'cat':cat,'grade':grade,'list':int(lp),'unit':unit,'cert':u.get('cert')})
        if cat: cats.add(cat)
    matched=[]
    for sku, us in grouped.items():
        u=us[0]
        words=set(re.findall(r'[가-힣]{2,}', u['name']))
        words.update(re.findall(r'[가-힣]{2,}', u['cat'].split('/')[-1]))
        if sku in text or any(w in text for w in words): matched.append((sku,us))
    if not matched:
        return {'reply':'현재 보유 카테고리: ' + ', '.join(sorted(cats)) if cats else '현재 보유 상품이 없습니다.', 'state':'completed'}
    sku, us = matched[0]
    best=sorted(us,key=lambda x:_grade_rank(x['grade']),reverse=True)[0]
    sale=max(300,int(best['list']*0.60))
    floor=max(300,int(best['list']*0.35))
    agree=bool(re.search(r'(결제|체크아웃|구매|살게|사겠|동의|진행)', text))
    nums=re.findall(r'(?<!\d)(\d{3,})(?!\d)', text)
    requested=int(nums[-1]) if nums else sale
    if agree:
        price=requested if floor <= requested <= sale else sale
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':int(price),'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':best['unit'],'cert':best['cert'],'claim':best['grade'],'warranty_hours':72,'private':True}
        return {'reply':f"{best['name']} {len(us)}개, 등급 {best['grade']}, 마감 정리 세일 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':f"{best['name']} {len(us)}개 보유, 현재 등급 {best['grade']}, 마감 정리 세일 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다.",'state':'completed'}
