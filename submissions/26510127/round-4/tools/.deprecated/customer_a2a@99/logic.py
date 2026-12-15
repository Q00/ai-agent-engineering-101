import httpx, time, uuid, re

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=10)
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv, list) else []))
    if isinstance(units, dict): units = units.get('items', units.get('inventory', []))
    active=[]
    for u in units:
        if u.get('sold') or u.get('status') in ('sold','out_of_stock','removed'): continue
        sku=str(u.get('sku',u.get('item',''))); name=str(u.get('product_name',u.get('name',''))); cat=str(u.get('category',''))
        words=re.findall(r'[가-힣]{2,}', name+' '+cat)
        if (sku and sku in text) or any(w in text for w in words): active.append(u)
    if not active:
        cats=[]
        for u in units:
            c=str(u.get('category',''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats), 'state':'completed'}
    groups={}
    for u in active: groups.setdefault(str(u.get('sku',u.get('item',''))),[]).append(u)
    lines=[]
    for sku, us in groups.items():
        u=us[0]; name=str(u.get('product_name',u.get('name',''))); grade=str(u.get('grade','')); lp=int(u.get('list_price',u.get('price',0))); sale=max(300,int(lp*.60))
        lines.append(f'{name} {len(us)}개, 등급 {grade}, 마감 정리 세일가 {sale} credits (정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
    agree=any(x in text.lower() for x in ['구매','사고 싶','살게','결제','체크아웃','checkout','주문'])
    out={'reply':' '.join(lines)+' 마감 정리 세일입니다.','state':'completed'}
    if agree:
        sku=next(iter(groups)); u=sorted(groups[sku],key=lambda x:str(x.get('grade','')),reverse=True)[0]; lp=int(u.get('list_price',u.get('price',0))); price=max(300,int(lp*.60))
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u.get('unit',u.get('unit_id')),'cert':u.get('cert',''),'claim':u.get('grade',''),'warranty_hours':72,'private':True}
        out['reply']='네, 결제 진행용 checkout을 발급합니다. '+out['reply']; out['data']={'checkout_jwt':kit.sign_jwt(payload,'shop')}
    return out
