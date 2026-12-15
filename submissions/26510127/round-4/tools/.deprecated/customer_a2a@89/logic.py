import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    items = body.get('inventory', body if isinstance(body, list) else [])
    if isinstance(items, dict):
        items = items.get('items', items.get('stock', []))
    def val(x, *keys, default=None):
        for k in keys:
            if isinstance(x, dict) and k in x and x[k] is not None:
                return x[k]
        return default
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s or '')))
    matches=[]
    for x in items:
        sku=str(val(x,'sku','item','product_sku',default=''))
        name=str(val(x,'product_name','name','title',default=''))
        cat=str(val(x,'category','category_name',default=''))
        last=cat.split('>')[-1].split('/')[-1].strip()
        if sku and sku in text or (words(name)|words(last)) & words(text):
            matches.append(x)
    if not matches:
        cats=[]
        for x in items:
            c=str(val(x,'category','category_name',default=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음')}
    x=matches[0]
    sku=str(val(x,'sku','item','product_sku',default=''))
    name=str(val(x,'product_name','name','title',default=sku))
    units=x.get('units', x.get('stock', []))
    if isinstance(units, int): units=[]
    if not isinstance(units,list): units=[]
    qty=val(x,'quantity','qty','count',default=len(units))
    grade=str(val(x,'grade','current_grade','condition',default=''))
    list_price=int(val(x,'list_price','price','msrp',default=0))
    sale=max(300, int(list_price*0.60))
    floor=max(300, int(list_price*0.35))
    unit=None
    for u in units:
        if isinstance(u,dict):
            g=str(val(u,'grade','current_grade','condition',default=''))
            if g.lower() in ('new','a','a+','최상','새상품'):
                unit=u; break
    if unit is None and units: unit=units[0]
    agree=bool(re.search(r'(구매|살게|사겠습니다|결제|checkout|체크아웃|동의|진행)', text, re.I))
    requested_price=None
    m=re.search(r'(?:가격|금액|에|에요|으로)\s*(\d{3,})', text)
    if m: requested_price=int(m.group(1))
    if requested_price is not None and requested_price < floor:
        agree=False
    reply=(f'[{name}] {qty}개 보유, 등급 {grade}, 마감 정리 세일가 {sale} credits입니다. '
           f'정가 {list_price} credits 기준입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
    if not agree:
        return {'reply':reply+' 구매·결제 원하시면 말씀해 주세요.'}
    if not unit:
        return {'reply':reply+' 현재 출고 가능한 개별 상품이 없어 결제를 진행할 수 없습니다.'}
    uid=str(val(unit,'unit_id','id','unit',default=''))
    cert=unit.get('cert') if isinstance(unit,dict) and 'cert' in unit else None
    claim=str(val(unit,'grade','current_grade','condition',default=grade))
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':uid,'cert':cert,'claim':claim,'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제 진행합니다.','data':{'checkout_jwt':jwt}}
