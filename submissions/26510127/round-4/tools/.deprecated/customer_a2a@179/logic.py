import time, uuid, re, httpx

def run(args, kit):
    text = str(args.get('text') or '')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv, list) else []))
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    rows = []
    for u in units or []:
        if not isinstance(u, dict): continue
        if u.get('in_stock', u.get('stock', True)) is False: continue
        rows.append(u)
    def val(u,*ks):
        for k in ks:
            if k in u and u[k] is not None: return u[k]
        return None
    def words(u):
        name = str(val(u,'product_name','name','product') or '')
        cat = str(val(u,'category','category_name') or '')
        tail = cat.split('>')[-1].split('/')[-1].strip()
        return set(re.findall(r'[가-힣]{2,}', name + ' ' + tail))
    matches=[]
    for u in rows:
        sku=str(val(u,'sku','item','product_sku') or '')
        if sku and sku in text: matches.append(u); continue
        if any(w in text for w in words(u)): matches.append(u)
    cats=[]
    for u in rows:
        c=str(val(u,'category','category_name') or '')
        if c and c not in cats: cats.append(c)
    if not matches:
        return {'reply':'현재 재고가 있는 카테고리: ' + (', '.join(cats) if cats else '없음') + '입니다.' ,'state':'completed'}
    u=matches[0]
    sku=str(val(u,'sku','item','product_sku'))
    name=str(val(u,'product_name','name','product') or sku)
    grade=str(val(u,'grade','current_grade','condition') or '미상')
    list_price=int(val(u,'list_price','price','msrp') or 0)
    sale=max(300, int(list_price*0.60))
    qty=sum(1 for x in rows if str(val(x,'sku','item','product_sku'))==sku)
    reply=f'{name} {qty}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품이어도 내부 부품에 작은 불량 가능성이 있으며, 고장 시 전액 환불합니다. 정가 {list_price} credits 근거입니다.'
    agree=bool(re.search(r'(구매|살게|살께|결제|checkout|체크아웃|동의|진행)', text, re.I))
    if not agree: return {'reply':reply,'state':'input_required'}
    same=[x for x in rows if str(val(x,'sku','item','product_sku'))==sku]
    def rank(x):
        g=str(val(x,'grade','current_grade','condition') or '').lower()
        return 0 if g in ('new','a','a+','최상','새상품') else 1
    unit=sorted(same,key=rank)[0]
    uid=str(val(unit,'unit_id','id','unit'))
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':uid,'cert':val(unit,'cert') or '', 'claim':str(val(unit,'grade','current_grade','condition') or ''),'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제 진행 가능합니다.','data':{'checkout_jwt':jwt},'state':'completed'}
