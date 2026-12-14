import httpx, uuid, time, re

def run(args, kit):
    text=str(args.get('text') or '')
    data=args.get('data') or {}
    if not isinstance(data,dict): data={}
    sku=data.get('sku') or data.get('item')
    grade=data.get('grade') or data.get('claim')
    try: qty=int(data.get('qty') or data.get('quantity') or 1)
    except Exception: qty=1
    if qty<1: return {'state':'rejected','reply':'구매 수량은 1개 이상이어야 합니다.'}
    if not sku:
        m=re.search(r'([A-Za-z0-9_-]+)',text)
        if m and any(c.isdigit() for c in m.group(1)): sku=m.group(1)
    if not grade:
        m=re.search(r'([ABC])\s*등급',text,re.I)
        if m: grade=m.group(1).upper()
    m=re.search(r'(\d+)\s*(?:개|병)',text)
    if m: qty=int(m.group(1))
    water_intent=('생수' in text or '물' in text)
    if not sku and not water_intent:
        return {'state':'rejected','reply':'지원하는 생수 상품이나 SKU를 입력해 주세요.'}
    if kit.testing:
        units=[{'sku':'water-500ml','unit':'unit-test-1','grade':'C','cert':'cert-c','price':2850,'expires_at':int(time.time())+86400},{'sku':'water-500ml','unit':'unit-test-2','grade':'B','cert':'cert-b','price':3100,'expires_at':int(time.time())+86400}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
    now=int(time.time())
    def ok(u):
        if u.get('expires_at') is not None:
            try:
                if int(u['expires_at'])<=now:return False
            except Exception: pass
        if sku and str(u.get('sku','')).lower()!=str(sku).lower():return False
        if grade and str(u.get('grade','')).upper()!=str(grade).upper():return False
        return bool(u.get('unit') and u.get('cert'))
    matches=[u for u in units if ok(u)]
    if len(matches)<qty:return {'state':'rejected','reply':'요청하신 상품, 등급 또는 수량의 재고가 없습니다.'}
    u=matches[0]; price=int(u.get('price') or u.get('sell_price') or u.get('unit_price') or 0)
    if price<=0:return {'state':'rejected','reply':'현재 판매 가격을 확인할 수 없습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 1개를 {price}크레딧에 구매하실 수 있습니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
