import httpx, uuid, time, re, json

def _price(grade):
    return {'A':3300,'B':3100,'C':2850}.get(str(grade).upper(), 2850)

def _requested(args):
    text=str(args.get('text') or '')
    data=args.get('data') or {}
    sku=data.get('sku') or data.get('item')
    grade=data.get('grade') or data.get('claim')
    qty=data.get('qty') or data.get('quantity') or 1
    if not sku:
        low=text.lower()
        if '생수' in text or 'water' in low:
            sku='water'
        else:
            m=re.search(r'\b[A-Za-z0-9_-]+\b', text)
            sku=m.group(0) if m and any(c.isdigit() for c in m.group(0)) else None
    if not grade:
        m=re.search(r'([ABC])\s*등급', text, re.I)
        if m: grade=m.group(1).upper()
    m=re.search(r'(\d+)\s*(?:개|병|병입|units?)', text, re.I)
    if m: qty=int(m.group(1))
    try: qty=int(qty)
    except: qty=1
    return sku, (str(grade).upper() if grade else None), qty

def _match(u, sku):
    if not sku: return False
    vals=[str(u.get(k,'')) for k in ('sku','name','product','item')]
    s=str(sku).lower()
    return any(s==v.lower() or s in v.lower() or ('water'==s and '생수' in v) or ('생수'==s and ('water' in v.lower() or '생수' in v)) for v in vals)

def run(args, kit):
    sku, grade, qty=_requested(args)
    if qty < 1 or qty > 100 or not sku:
        return {'state':'rejected','reply':'상품 SKU 또는 수량을 확인해 주세요.'}
    if kit.testing:
        units=[{'sku':'water_c','unit':'unit-test-1','grade':'C','cert':'cert-test','expires_at':int(time.time())+3600,'cost':2000}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        r.raise_for_status(); units=r.json()['units']
    now=int(time.time()); found=[]
    for u in units:
        exp=u.get('expires_at',u.get('expiry',u.get('expires')))
        if exp:
            try:
                if isinstance(exp,str):
                    exp=int(exp)
                if float(exp)<=now: continue
            except: pass
        if _match(u,sku) and (not grade or str(u.get('grade','')).upper()==grade): found.append(u)
    if len(found)<qty:
        return {'state':'rejected','reply':'요청하신 상품·등급의 재고가 부족합니다.'}
    u=found[0]; actual=str(u.get('grade','')).upper(); price=_price(actual)
    cost=u.get('cost',u.get('unit_cost',0))
    try: cost=float(cost)
    except: cost=0
    if price<=cost:
        return {'state':'rejected','reply':'현재 가격으로는 판매 가능한 수익성이 없습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u['sku']} {actual}등급 {price}크레딧 상품을 확인했습니다. 결제를 진행해 주세요.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
