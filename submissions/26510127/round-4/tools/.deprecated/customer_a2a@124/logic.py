import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and k in x: return x[k]
        return None
    groups = {}
    cats=[]
    for u in units:
        sku=val(u,'sku','item','product_sku')
        name=val(u,'name','product_name','product') or ''
        cat=val(u,'category','category_name') or ''
        grade=val(u,'grade','current_grade') or ''
        groups.setdefault(sku,[]).append(u)
        if cat and cat not in cats: cats.append(cat)
    matches=[]
    for sku, us in groups.items():
        u=us[0]; name=str(val(u,'name','product_name','product') or '')
        cat=str(val(u,'category','category_name') or '')
        last=cat.split('>')[-1].strip()
        words=set(re.findall(r'[가-힣]{2,}', name+' '+last))
        if str(sku) in text or any(w in text for w in words): matches.append((sku,us,name,cat))
    agree=any(x in text.lower() for x in ['구매','살게','결제','checkout','체크아웃','동의','주문'])
    if not matches:
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    sku,us,name,cat=matches[0]
    def grade_rank(u):
        g=str(val(u,'grade','current_grade') or '')
        return {'A':0,'A+':0,'S':-1,'B':1,'C':2}.get(g,1)
    u=sorted(us,key=grade_rank)[0]
    list_price=int(val(u,'list_price','price','original_price') or 0)
    sale=max(300,(list_price*60)//100)
    grade=str(val(u,'grade','current_grade') or '')
    reply=f'마감 정리 세일입니다. {name}({sku}) {len(us)}개 보유, 현재 등급 {grade}, 마감 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree: return {'reply':reply}
    unit=str(val(u,'unit','unit_id','id'))
    cert=val(u,'cert','certificate')
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit,'claim':grade,'warranty_hours':72,'private':True}
    if cert is not None: payload['cert']=cert
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제 진행 가능합니다.','data':{'checkout_jwt':jwt},'state':'completed'}
