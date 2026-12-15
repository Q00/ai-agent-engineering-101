import httpx, time, uuid, re

def run(args, kit):
    text = str(args.get('text',''))
    base = kit.market.rstrip('/')
    tok = kit.token('shop')
    headers = {'authorization': 'Bearer '+tok}
    r = httpx.get(base+'/api/inventory', headers=headers, timeout=20)
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and k in x: return x[k]
        return None
    grouped = {}
    for u in units:
        sku = val(u,'sku','item','product_sku')
        if not sku: continue
        grouped.setdefault(sku,[]).append(u)
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s)))
    matched=[]
    for sku, us in grouped.items():
        u=us[0]
        name=val(u,'name','product_name','title') or sku
        cat=val(u,'category','category_name') or ''
        if sku in text or words(name)&words(text) or words(cat.split('/')[-1])&words(text) or words(name)&words(text):
            matched.append((sku,us,name,cat))
    if not matched:
        cats=[]
        for us in grouped.values():
            c=val(us[0],'category','category_name') or '상품'
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats), 'state':'completed'}
    agree = bool(re.search(r'(구매|살게|결제|checkout|체크아웃|동의|주문)', text, re.I))
    lines=[]
    chosen=None
    for sku,us,name,cat in matched:
        def grade(u): return val(u,'grade','current_grade','condition') or '미상'
        def listprice(u): return int(val(u,'list_price','price','original_price','retail_price') or 0)
        us=sorted(us,key=lambda u: {'A':0,'B':1,'C':2}.get(str(grade(u)).upper(),9))
        u=us[0]; lp=listprice(u); sale=max(300,(lp*60)//100)
        lines.append(f'{name}({sku}) {len(us)}개, 현재 등급 {grade(u)}, 마감 세일가 {sale} credits (정가 {lp} credits)')
        if chosen is None: chosen=(sku,us,u,name,lp,sale)
    reply='마감 정리 세일입니다! '+'; '.join(lines)+'. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    if not agree: return {'reply':reply+' 구매·결제를 원하시면 말씀해 주세요.', 'state':'completed'}
    sku,us,u,name,lp,sale=chosen
    unit=val(u,'unit','unit_id','id')
    cert=val(u,'cert','certificate')
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':val(u,'grade','current_grade','condition') or '미상','warranty_hours':72,'private':True}
    if cert is None: payload.pop('cert')
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제용 checkout을 발급했습니다.', 'data':{'checkout_jwt':jwt}, 'state':'completed'}
