import base64, json, re, time, uuid
import httpx

def b64u(x):
    return base64.urlsafe_b64encode(x).rstrip(b'=') .decode()

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = units.get('items', units.get('inventory', []))
    products = {}
    for u in units:
        if not isinstance(u, dict): continue
        if u.get('status') not in (None, 'in_stock', 'available', 'stock'): continue
        sku = u.get('sku') or u.get('item')
        if not sku: continue
        products.setdefault(sku, []).append(u)
    def words(u):
        name = str(u.get('product_name') or u.get('name') or u.get('product') or '')
        cat = str(u.get('category') or '')
        last = cat.split('>')[-1].split('/')[-1].strip()
        return set(re.findall(r'[가-힣]{2,}', name+' '+last))
    matches=[]
    for sku, us in products.items():
        if sku in text or any(w in text for u in us for w in words(u)):
            matches.append((sku,us))
    if not matches:
        cats=[]
        for us in products.values():
            for u in us:
                c=str(u.get('category') or u.get('product_name') or u.get('name') or '')
                if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats)+' 입니다.', 'state':'completed'}
    sku, us = matches[0]
    def grade(u): return u.get('grade') or u.get('claim') or '미정'
    order={'S':0,'A':1,'B':2,'C':3}
    us=sorted(us,key=lambda u:order.get(str(grade(u)).upper(),9))
    u=us[0]
    name=str(u.get('product_name') or u.get('name') or sku)
    list_price=int(u.get('list_price') or u.get('price') or u.get('msrp') or 0)
    sale=max(300, int(list_price*0.60))
    agree=bool(re.search(r'(구매|살게|결제|checkout|체크아웃|주문|진행|네)', text, re.I))
    common=f'{name} {len(us)}개, 현재 등급 {grade(u)}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree:
        return {'reply':common+' 원하시면 결제 진행하겠습니다.', 'state':'input_required'}
    unit=str(u.get('unit') or u.get('unit_id') or u.get('id'))
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit,'cert':u.get('cert',''),'claim':grade(u),'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':common+' 결제용 서명을 발급했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}
