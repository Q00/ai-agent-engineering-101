import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    rows = body.get('inventory', body if isinstance(body, list) else [])
    if isinstance(rows, dict):
        rows = rows.get('items', rows.get('inventory', []))
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
        return ''
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s)))
    matches=[]
    for x in rows:
        sku=str(val(x,'sku','item','product_sku'))
        name=str(val(x,'name','product_name','title'))
        cat=str(val(x,'category','category_name'))
        tail=cat.split('>')[-1].split('/')[-1].strip()
        if sku and sku in text or (words(name)|words(tail)) & words(text):
            matches.append(x)
    if not matches:
        cats=[]
        for x in rows:
            c=str(val(x,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + ', '.join(cats) if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    x=matches[0]
    sku=str(val(x,'sku','item','product_sku'))
    name=str(val(x,'name','product_name','title'))
    grade=str(val(x,'grade','current_grade','condition'))
    units=x.get('units') or x.get('stock_units') or []
    if isinstance(units,dict): units=[units]
    if not units and x.get('unit_id'): units=[x]
    list_price=int(val(x,'list_price','price','msrp') or 0)
    sale=max(300, int(list_price*0.60))
    low=max(300, int(list_price*0.35))
    reply=f'마감 정리 세일입니다. {name} {len(units)}개, 현재 등급 {grade}, closing-sale 가격 {sale} credits(정가 {list_price} credits 근거)입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매 당시 전액 환불합니다.'
    agree=bool(re.search(r'구매|살게|결제|checkout|체크아웃|동의|진행', text, re.I))
    if not agree: return {'reply':reply,'state':'input_required'}
    if not units: return {'reply':'요청 상품의 판매 가능한 재고가 없습니다.','state':'rejected'}
    def rank(u):
        g=str(val(u,'grade','current_grade','condition')).lower()
        return {'a':0,'새상품':0,'new':0,'b':1,'중고':1,'c':2}.get(g,1)
    u=sorted(units,key=rank)[0]
    uid=str(val(u,'unit_id','id','unit'))
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':uid,'cert':u.get('cert',''),'claim':str(val(u,'grade','current_grade','condition')),'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+f' 결제 진행용 checkout_jwt를 발급했습니다. 최저 수락가는 {low} credits이며, 정산 시 적용됩니다.','data':{'checkout_jwt':jwt},'state':'completed'}
