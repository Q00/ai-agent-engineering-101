import httpx, time, uuid

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if kit.testing:
        units = [
            {'sku':'water_500ml','unit':'water_500ml','grade':'C','cert':'cert-c','price':2850,'expires_at':int(time.time())+86400,'cost':2000},
            {'sku':'water_500ml','unit':'water_500ml','grade':'B','cert':'cert-b','price':3100,'expires_at':int(time.time())+86400,'cost':2200}
        ]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        r.raise_for_status(); units=r.json()['units']
    sku=data.get('sku') or data.get('item')
    grade=(data.get('grade') or data.get('claim') or '').upper() or None
    qty=int(data.get('qty') or data.get('quantity') or 1)
    low=text.lower()
    if not sku:
        if '생수' in text or 'water' in low: sku='water_500ml'
    for g in ('A','B','C'):
        if g+'등급' in text or ('grade '+g.lower()) in low: grade=g
    if not sku or qty < 1: return {'state':'rejected','reply':'상품명과 구매 수량을 확인해 주세요.'}
    now=int(time.time()); matches=[]
    for u in units:
        us=str(u.get('sku','')); name=str(u.get('name',''))
        if not (us==sku or sku in us or us in sku or sku in name or ('생수' in text and 'water' in us)) : continue
        if grade and str(u.get('grade','')).upper()!=grade: continue
        exp=u.get('expires_at',u.get('expiry',u.get('expires'))) 
        if exp is not None:
            try:
                if isinstance(exp,str): exp=int(exp)
                if exp <= now: continue
            except: pass
        price=int(u.get('price',u.get('sell_price',0)))
        cost=int(u.get('cost',u.get('unit_cost',0)))
        if price<=cost: continue
        matches.append(u)
    if len(matches)<qty: return {'state':'rejected','reply':'요청하신 상품 또는 등급의 유효 재고가 부족합니다.'}
    u=matches[0]; price=int(u.get('price',u.get('sell_price',0)))
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 {qty}개 주문이 확인되었습니다. 개당 {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}

def _unused(): pass
