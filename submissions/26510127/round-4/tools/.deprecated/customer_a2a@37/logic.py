import httpx, time, uuid

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=10)
    r.raise_for_status()
    body = r.json()
    items = body.get('inventory', body.get('items', body if isinstance(body,list) else []))
    if isinstance(items, dict):
        items = items.get('items', [])
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
        return None
    def units(x):
        u=val(x,'units','stock','inventory')
        return u if isinstance(u,list) else []
    def tokens(x):
        name=str(val(x,'product_name','name','product') or '')
        cat=str(val(x,'category','category_name') or '')
        sku=str(val(x,'sku','item','product_sku') or '')
        words=set([sku])
        for s in (name,cat.split('/')[-1],cat.split('>')[-1]):
            for w in s.replace('-',' ').replace('/',' ').split():
                if len(w)>=2: words.add(w)
        return words
    matches=[]
    for x in items:
        if not isinstance(x,dict): continue
        if any(str(w) and str(w).lower() in text.lower() for w in tokens(x)):
            us=units(x)
            if us: matches.append((x,us))
    if not matches:
        cats=[]
        for x in items:
            c=str(val(x,'category','category_name') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음'), 'state':'completed'}
    agreed=any(k in text.lower() for k in ['구매','살게','결제','checkout','체크아웃','주문','동의','진행'])
    lines=[]
    chosen=None
    for x,us in matches:
        sku=str(val(x,'sku','item','product_sku'))
        name=str(val(x,'product_name','name','product') or sku)
        grade=str(val(us[0],'grade','current_grade') or val(x,'grade','current_grade') or '일반')
        listp=int(val(x,'list_price','price','list') or 0)
        sale=max(300, int(listp*0.60))
        lines.append(f'{name}({sku}) {len(us)}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits (정가 {listp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
        if chosen is None: chosen=(x,us,sku,name,grade,listp,sale)
    if not agreed:
        return {'reply':'마감 정리 세일입니다.\n'+'\n'.join(lines), 'state':'completed'}
    x,us,sku,name,grade,listp,sale=chosen
    u=sorted(us,key=lambda z: str(val(z,'grade','current_grade') or ''))[0]
    unit=str(val(u,'unit_id','unit','id'))
    cert=val(u,'cert','certificate')
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':str(val(u,'grade','current_grade') or grade),'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':f'{name} {unit} 1개 checkout 준비 완료입니다. 마감 정리 세일가 {sale} credits, 고장 시 전액 환불합니다.','data':{'checkout_jwt':jwt},'state':'completed'}
