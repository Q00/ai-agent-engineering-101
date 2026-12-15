import time, uuid, re
import httpx

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=15)
    r.raise_for_status()
    inv = r.json()
    units = inv.get('inventory', inv if isinstance(inv, list) else [])
    matches = []
    for u in units:
        if int(u.get('quantity', 1)) <= 0 or u.get('sold'):
            continue
        name = str(u.get('product_name', u.get('name','')))
        sku = str(u.get('sku',''))
        cat = str(u.get('category','')).split('/')[-1]
        words = [w for w in re.findall(r'[가-힣]{2,}', name + ' ' + cat)]
        if sku and sku in text or any(w in text for w in words):
            matches.append(u)
    if not matches:
        cats = sorted(set(str(u.get('category','')).split('/')[-1] for u in units if int(u.get('quantity',1)) > 0))
        return {'reply':'현재 보유 카테고리: ' + ', '.join(cats), 'state':'completed'}
    u = sorted(matches, key=lambda x: {'A':0,'B':1,'C':2}.get(str(x.get('grade','')),9))[0]
    qty = int(u.get('quantity',1)); grade = u.get('grade','')
    lp = int(u.get('list_price', u.get('price',0)))
    sale = max(300, int(lp * 0.60))
    low = max(300, int(lp * 0.35))
    name = u.get('product_name', u.get('name',''))
    base = f'{name}은(는) {qty}개, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 정가 {lp} credits 근거입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree = any(x in text.lower() for x in ['구매','살게','결제','checkout','체크아웃','동의'])
    if not agree:
        return {'reply':base + f' 협의 가능한 최저 가격은 {low} credits입니다.', 'state':'completed'}
    payload = {'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit_id'],'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':base + ' 결제용 checkout_jwt를 전달합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
