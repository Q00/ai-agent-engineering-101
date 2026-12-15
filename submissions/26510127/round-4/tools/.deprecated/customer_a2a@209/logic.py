import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer ' + kit.token('shop')}, timeout=20)
    r.raise_for_status()
    inv = r.json()
    units = inv.get('items', inv.get('inventory', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = units.get('items', [])
    matches=[]
    for u in units:
        if not u.get('in_stock', u.get('status','in_stock') in ('in_stock','available')): continue
        sku=str(u.get('sku',u.get('item','')))
        name=str(u.get('product_name',u.get('name','')))
        cat=str(u.get('category',''))
        last=cat.split('>')[-1].strip().split('/')[-1].strip()
        words=set(re.findall(r'[가-힣]{2,}', name+' '+last))
        if sku in text or any(w in text for w in words): matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(u.get('category','')).split('>')[-1].strip()
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    bysku={}
    for u in matches: bysku.setdefault(str(u.get('sku',u.get('item',''))),[]).append(u)
    sku=list(bysku)[0]; us=bysku[sku]
    def grade(u): return {'new':0,'A':1,'B':2,'C':3}.get(str(u.get('grade','')),9)
    us.sort(key=grade)
    u=us[0]
    name=str(u.get('product_name',u.get('name',sku)))
    g=str(u.get('grade',''))
    lp=int(u.get('list_price',u.get('price',0)))
    sale=max(300, int(lp*0.60))
    agreeable=bool(re.search(r'동의|결제|checkout|구매|살게|사겠습니다|진행', text, re.I))
    reply=f'마감 정리 세일입니다! {name} {len(us)}개, 현재 등급 {g}, 판매가 {sale} credits(정가 {lp} credits)입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 나면 판매가 전액 환불합니다.'
    out={'reply':reply}
    if agreeable:
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u.get('unit_id',u.get('unit')),'cert':u.get('cert',''),'claim':g,'warranty_hours':72,'private':True}
        if not payload['unit']: return out
        out['data']={'checkout_jwt':kit.sign_jwt(payload,'shop')}
    return out
