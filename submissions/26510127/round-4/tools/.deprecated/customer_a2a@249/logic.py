import time, uuid, re, httpx

def run(args, kit):
    text = str(args.get('text',''))
    token = kit.token('shop')
    headers = {'authorization': 'Bearer ' + token}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    rows = body.get('inventory', body.get('items', body if isinstance(body, list) else []))
    if isinstance(rows, dict):
        rows = rows.get('items', rows.get('units', []))
    if not isinstance(rows, list): rows = []
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and k in x and x[k] is not None: return x[k]
        return ''
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s)))
    q = text.lower()
    matches=[]
    for u in rows:
        sku=str(val(u,'sku','item','product_sku'))
        name=str(val(u,'product_name','name','product'))
        cat=str(val(u,'category','category_name'))
        tail=cat.split('>')[-1].split('/')[-1].strip()
        if sku and sku.lower() in q or words(name)|words(tail) & words(text):
            matches.append(u)
    if not matches:
        cats=[]
        for u in rows:
            c=str(val(u,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음'), 'state':'completed'}
    sku=str(val(matches[0],'sku','item','product_sku'))
    same=[u for u in rows if str(val(u,'sku','item','product_sku'))==sku]
    def grade(u): return str(val(u,'grade','current_grade','condition'))
    rank={'A':0,'새상품':0,'B':1,'C':2}
    unit=sorted(same,key=lambda u:rank.get(grade(u),9))[0]
    name=str(val(unit,'product_name','name','product'))
    list_price=int(val(unit,'list_price','price','retail_price') or 0)
    sale=max(300, int(list_price*0.60))
    lower=max(300, int(list_price*0.35))
    agree=any(x in text.lower() for x in ['구매','결제','checkout','살게','사겠습니다','주문','동의'])
    count=len(same)
    reply=f'{name} {count}개 보유, 현재 등급 {grade(unit)}, 마감 정리 세일 가격 {sale} credits (정가 {list_price} credits)입니다. 새상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 결제 전액 환불합니다.'
    if agree:
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':val(unit,'unit_id','unit','id'),'cert':val(unit,'cert','certificate'),'claim':grade(unit),'warranty_hours':72,'private':True}
        return {'reply':reply+' 결제 진행하겠습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':reply+' 원하시면 결제해 드리겠습니다.','state':'completed'}
