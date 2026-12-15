import json, re, time, uuid, httpx

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=15)
    r.raise_for_status()
    raw = r.json()
    inv = raw.get('inventory', raw.get('items', raw if isinstance(raw,list) else []))
    if isinstance(inv, dict):
        inv = inv.get('items', inv.get('units', []))
    units=[]
    for x in inv:
        if not isinstance(x,dict): continue
        if x.get('status') in ('sold','removed','broken','out'): continue
        sku=x.get('sku') or x.get('item')
        if not sku: continue
        units.append(x)
    def val(x,*ks):
        for k in ks:
            if x.get(k) is not None: return x[k]
        return None
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s or '')))
    qwords=words(text)
    groups={}
    for u in units:
        sku=str(u.get('sku') or u.get('item'))
        name=str(val(u,'product_name','name','title') or sku)
        cat=str(val(u,'category','category_name') or '')
        if sku in text or qwords & (words(name)|words(cat.split('>')[-1].split('/')[-1])):
            groups.setdefault(sku,[]).append(u)
    if not groups:
        cats=[]
        for u in units:
            c=str(val(u,'category','category_name') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음') + '.', 'state':'completed'}
    sku, us = next(iter(groups.items()))
    def grade(u): return str(val(u,'grade','condition','claim') or '미상')
    rank={'new':0,'A':0,'S':0,'새상품':0,'B':1,'C':2}
    us=sorted(us,key=lambda u:rank.get(grade(u),1))
    u=us[0]
    listp=val(u,'list_price','price','msrp','original_price')
    try: listp=int(listp)
    except: listp=0
    sale=max(300, int(listp*0.60))
    low=max(300, int(listp*0.35))
    agree=bool(re.search(r'(구매|살게|결제|checkout|체크아웃|동의|주문)',text,re.I))
    name=str(val(u,'product_name','name','title') or sku)
    msg=f'마감 정리 세일입니다! {name}({sku}) {len(us)}개 보유, 현재 등급 {grade(u)}, 판매가 {sale} credits(정가 {listp} credits)입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    if not agree: return {'reply':msg,'state':'completed'}
    unit=str(val(u,'unit_id','unit','id') or '')
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit,'cert':u.get('cert') if u.get('cert') is not None else None,'claim':grade(u),'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':msg+' 결제용 checkout을 준비했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}
