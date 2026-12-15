import httpx, re, time

def run(args, kit):
    text = args.get('text','')
    low = text.lower()
    try:
        r = httpx.get(kit.market+'/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=15)
        units = r.json().get('units', [])
    except Exception:
        units = []
    if not units:
        return {'reply':'TrueGrade Market(bjeon01)입니다. 현재 재고가 없습니다.','state':'input_required'}
    # identify by SKU or name keywords; if only one product, use it
    chosen = None
    for u in units:
        if u.get('sku','').lower() in low or (u.get('name') and any(k in u['name'].lower() for k in low.split() if len(k)>1)):
            chosen = u; break
    if chosen is None and len({u.get('sku') for u in units}) == 1:
        chosen = units[0]
    if chosen is None:
        names = []
        for u in units:
            if u.get('name') not in names: names.append(u.get('name'))
        return {'reply':'TrueGrade Market(bjeon01)입니다. 찾으시는 상품명이나 SKU를 알려 주세요. 현재 상품: '+'; '.join(names), 'state':'input_required'}
    sku=chosen.get('sku'); cost=int(chosen.get('cost',0)); listed=int(chosen.get('list_price',0))
    # accept explicit numeric bargaining only if profitable, otherwise use list price
    nums=[int(x) for x in re.findall(r'(?<![A-Za-z])\d{3,}', text)]
    price=listed
    for n in nums:
        if n >= cost + (n//100) + 210: price=n; break
    fee=price//100+210
    if price <= cost+fee: price=max(listed,cost+fee+1)
    name=chosen.get('name',sku); grade=chosen.get('grade','확인 불가')
    base=f"TrueGrade Market(bjeon01)입니다. {name}은(는) {price} credits, {grade}등급, 현재 1개입니다. 원가와 수수료를 반영한 가격이며 보증은 별도 약속 없이 상품 등급 그대로입니다. 구매하시려면 ‘구매’ 또는 ‘주문’이라고 답해 주세요."
    intent=any(w in low for w in ['구매','주문','살게','살게요','사고','결제','buy','order','checkout'])
    if not intent:
        return {'reply':base,'state':'input_required'}
    payload={'id':'checkout-'+str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':'customer-'+str(time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':chosen.get('unit'),'cert':chosen.get('cert'),'claim':'A' if grade=='A' else ('B' if grade=='B' else 'C'),'warranty_hours':0}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':base+' 주문 확인용 checkout_jwt를 전달합니다. 고객 주문에서 결제를 완료해 주세요.','data':{'checkout_jwt':jwt},'state':'input_required'}
