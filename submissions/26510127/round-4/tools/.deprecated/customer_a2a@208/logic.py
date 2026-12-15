import httpx, time, uuid, re

def run(args, kit):
    text = str(args.get('text',''))
    low = text.lower()
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=15)
    r.raise_for_status()
    raw = r.json()
    inv = raw.get('inventory', raw)
    units = inv if isinstance(inv, list) else inv.get('items', inv.get('inventory', []))
    if isinstance(units, dict):
        units = [dict(v, sku=k) if isinstance(v,dict) else {'sku':k,'value':v} for k,v in units.items()]
    def val(u,*ks):
        for k in ks:
            if k in u and u[k] is not None: return u[k]
        return None
    groups = {}
    for u in units:
        sku = str(val(u,'sku','item','product_sku') or '')
        if not sku: continue
        groups.setdefault(sku, []).append(u)
    def words(u):
        name = str(val(u,'name','product_name','title') or '')
        cat = str(val(u,'category','category_name') or '')
        tail = cat.split('>')[-1].split('/')[-1].strip()
        return [w for w in re.findall(r'[가-힣]{2,}', name + ' ' + tail)]
    matches=[]
    for sku, us in groups.items():
        sample=us[0]
        name=str(val(sample,'name','product_name','title') or sku)
        hay=sku + ' ' + name + ' ' + ' '.join(words(sample))
        if sku in text or any(w in text for w in words(sample)):
            matches.append((sku,us,name))
    def grade(u): return str(val(u,'grade','current_grade','condition') or '미표기')
    def listprice(u):
        x=val(u,'list_price','price','catalog_price','msrp')
        try: return int(x)
        except: return 0
    if not matches:
        cats=[]
        for us in groups.values():
            c=str(val(us[0],'category','category_name') or '기타')
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + ', '.join(cats) if cats else '현재 보유 재고가 없습니다.' ,'state':'completed'}
    sku, us, name = matches[0]
    u=sorted(us,key=lambda z: {'A':0,'B':1,'C':2}.get(grade(z),9))[0]
    lp=listprice(u); sale=max(300, int(lp*0.60)); floor=max(300, int(lp*0.35))
    info=f'{name} ({sku}) {len(us)}개, 현재 등급 {grade(u)}, 마감 정리 세일가 {sale} credits (정가 {lp} credits). 협의 가능 가격은 {floor} credits 이상입니다. 새 상품이어도 내부 부품 불량 가능성이 소량 있으며, 고장 시 판매가 전액 환불합니다.'
    agree=any(x in low for x in ['구매','결제','주문','checkout','살게','사겠습니다','동의','진행'])
    if not agree:
        return {'reply':info,'state':'completed'}
    unit=str(val(u,'unit','unit_id','id') or '')
    cert=val(u,'cert','certificate')
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':grade(u),'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':info+' 결제용 checkout_jwt를 발급했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}
