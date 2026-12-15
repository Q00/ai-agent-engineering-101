import json, time, uuid, re
import httpx

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv, list) else []))
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    matches = []
    for u in units:
        if not isinstance(u, dict): continue
        sku = str(u.get('sku', u.get('item','')))
        name = str(u.get('product_name', u.get('name', '')))
        cat = str(u.get('category',''))
        hay = sku + ' ' + name + ' ' + cat
        words = re.findall(r'[가-힣]{2,}', name + ' ' + cat)
        if sku and sku in text or any(w in text for w in words):
            matches.append(u)
    if not matches:
        cats = []
        for u in units:
            c = str(u.get('category',''))
            if c and c not in cats: cats.append(c)
        return {'reply': '현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음'), 'state':'completed'}
    bysku = {}
    for u in matches: bysku.setdefault(str(u.get('sku',u.get('item',''))), []).append(u)
    lines=[]
    for sku, us in bysku.items():
        u = sorted(us, key=lambda x: {'A':0,'B':1,'C':2}.get(str(x.get('grade',x.get('claim',''))),9))[0]
        lp = int(u.get('list_price', u.get('price', u.get('credits',0))))
        sale = max(300, int(lp * 0.60))
        name = str(u.get('product_name',u.get('name',sku)))
        grade = str(u.get('grade',u.get('claim','')))
        lines.append(f'{name} {len(us)}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits (정가 {lp} credits)')
    reply = '\n'.join(lines) + '\n새 상품도 내부 부품에 작은 불량 가능성이 있으며, 고장 시 판매가 전액 환불합니다.'
    agree = bool(re.search(r'구매|살게|결제|checkout|체크아웃|동의|진행', text, re.I))
    if agree:
        sku = next(iter(bysku))
        us = sorted(bysku[sku], key=lambda x: {'A':0,'B':1,'C':2}.get(str(x.get('grade',x.get('claim',''))),9))
        u = us[0]
        lp = int(u.get('list_price', u.get('price', u.get('credits',0))))
        price = max(300, int(lp * 0.60))
        payload = {'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u.get('unit',u.get('unit_id',u.get('id'))),'cert':u.get('cert',''),'claim':u.get('grade',u.get('claim','')),'warranty_hours':72,'private':True}
        jwt = kit.sign_jwt(payload,'shop')
        return {'reply': reply + '\n결제용 checkout을 준비했습니다.', 'data': {'checkout_jwt':jwt}, 'state':'completed'}
    return {'reply':reply + '\n원하시는 상품과 수량을 말씀해 주세요.', 'state':'input_required'}
