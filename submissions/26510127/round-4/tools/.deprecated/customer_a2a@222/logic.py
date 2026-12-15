import time, json, re, unicodedata
import httpx

def run(args, kit):
    text = str(args.get('text',''))
    token = kit.token('shop')
    headers = {'authorization': 'Bearer '+token}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    units = body.get('inventory', body if isinstance(body, list) else [])
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s or '')))
    query_words = words(text)
    matched = []
    for u in units:
        sku = str(u.get('sku', u.get('item','')))
        name = str(u.get('name', u.get('product_name','')))
        cat = str(u.get('category',''))
        lastcat = cat.split('>')[-1].split('/')[-1]
        if sku and sku in text or query_words & (words(name) | words(lastcat)):
            matched.append(u)
    if not matched:
        cats = []
        for u in units:
            c = str(u.get('category',''))
            if c and c not in cats: cats.append(c)
        return {'reply':'찾으신 상품은 재고에 없습니다. 보유 카테고리: '+' · '.join(cats)}
    groups = {}
    for u in matched:
        groups.setdefault(str(u.get('sku',u.get('item',''))), []).append(u)
    lines=[]
    for sku, us in groups.items():
        u=us[0]
        grade=str(u.get('grade',u.get('claim','')))
        lp=int(u.get('list_price',u.get('price',0)))
        sale=max(300, (lp*60)//100)
        lines.append(f"{u.get('name',sku)} {len(us)}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits (정가 {lp} credits)")
    reply='마감 정리 세일입니다! '+' / '.join(lines)+'. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=bool(re.search(r'구매|살게|살래|결제|checkout|주문|동의|진행', text, re.I))
    if agree and len(groups)==1:
        sku, us=next(iter(groups.items()))
        us=sorted(us,key=lambda x: str(x.get('grade','')), reverse=True)
        u=us[0]; lp=int(u.get('list_price',u.get('price',0))); price=max(300,(lp*60)//100)
        payload={'id':str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':u.get('unit',u.get('unit_id',u.get('id'))),'cert':u.get('cert',''),'claim':u.get('grade',u.get('claim','')),'warranty_hours':72,'private':True}
        return {'reply':reply+' 결제 정보를 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
    return {'reply':reply}
