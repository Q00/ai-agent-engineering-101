import httpx, time, uuid, re

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = units.get('units', units.get('items', []))
    rows=[]
    for u in units:
        if not isinstance(u,dict): continue
        sku=str(u.get('sku',u.get('item','')))
        name=str(u.get('name',u.get('product_name',u.get('product',''))))
        cat=str(u.get('category',''))
        grade=str(u.get('grade',u.get('claim',u.get('condition',''))))
        price=int(u.get('list_price',u.get('price',u.get('msrp',0))) or 0)
        uid=str(u.get('unit',u.get('unit_id',u.get('id',''))))
        cert=u.get('cert',None)
        rows.append((u,sku,name,cat,grade,price,uid,cert))
    def words(s):
        return set(re.findall(r'[가-힣]{2,}',s))
    qwords=words(text)
    matched=[]
    for row in rows:
        u,sku,name,cat,grade,lp,uid,cert=row
        tail=cat.split('>')[-1].split('/')[-1].strip()
        if sku and sku in text or qwords & (words(name)|words(tail)):
            matched.append(row)
    if not matched:
        cats=[]
        for _,_,_,cat,_,_,_,_ in rows:
            if cat and cat not in cats: cats.append(cat)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats), 'state':'completed'}
    bysku={}
    for row in matched: bysku.setdefault(row[1],[]).append(row)
    wants_checkout=any(x in text for x in ['결제','구매','살게','주세요','체크아웃','checkout','진행'])
    lines=[]
    for sku,rs in bysku.items():
        best=sorted(rs,key=lambda x: str(x[4]))[0]
        lp=best[5]; sale=max(300,(lp*60)//100)
        lines.append(f'{best[2]} {len(rs)}개 · 등급 {best[4]} · 마감 정리 세일 {sale} credits (정가 {lp} credits)')
    policy='새 상품이어도 내부 부품 불량 가능성이 소량 있으며, 고장 시 판매가 전액 환불합니다.'
    if not wants_checkout:
        return {'reply':'마감 정리 세일입니다. '+' / '.join(lines)+'. '+policy, 'state':'input_required'}
    row=sorted(matched,key=lambda x: str(x[4]))[0]
    u,sku,name,cat,grade,lp,uid,cert=row
    sale=max(300,(lp*60)//100)
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':uid,'claim':grade,'warranty_hours':72,'private':True}
    if cert is not None: payload['cert']=cert
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':f'{name} {grade} {sale} credits로 결제 준비했습니다. '+policy,'data':{'checkout_jwt':jwt},'state':'completed'}
