import httpx, uuid, time, re

def _norm(s):
    return str(s or '').strip().lower().replace(' ','').replace('-','')

def _qty(text, data):
    for x in [data.get('qty') if isinstance(data,dict) else None, data.get('quantity') if isinstance(data,dict) else None]:
        try:
            if x is not None: return int(x)
        except: pass
    m=re.search(r'(\d+)\s*(?:개|병|봉|포|알|팩|kg|킬로)', str(text or '').lower())
    return int(m.group(1)) if m else 1

def run(args, kit):
    text=str(args.get('text') or '')
    data=args.get('data') if isinstance(args.get('data'),dict) else {}
    if kit.testing:
        units=[{'sku':'water-c','unit':'u-test-c','grade':'C','cert':'cert-c','name':'생수','price':2850,'expires_at':int(time.time())+86400,'cost':2000}, {'sku':'water-b','unit':'u-test-b','grade':'B','cert':'cert-b','name':'생수','price':3100,'expires_at':int(time.time())+86400,'cost':2200}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        r.raise_for_status(); units=r.json()['units']
    sku=str(data.get('sku') or '').strip()
    requested_grade=str(data.get('grade') or '').upper().strip()
    n=_qty(text,data)
    if n<1: return {'state':'rejected','reply':'구매 수량은 1개 이상이어야 합니다.'}
    candidates=[]
    for u in units:
        usku=str(u.get('sku','')); name=str(u.get('name',usku))
        hay=_norm(usku+' '+name)
        product_ok=bool(sku and (_norm(sku)==_norm(usku) or _norm(sku) in hay)) or (not sku and any(k in _norm(text) for k in ['생수','물','water']) and ('water' in hay or '생수' in hay or '물' in hay))
        if not product_ok: continue
        grade=str(u.get('grade','')).upper()
        if requested_grade and grade!=requested_grade: continue
        exp=u.get('expires_at',u.get('expiry'))
        try:
            if exp is not None and float(exp)<=time.time(): continue
        except: pass
        candidates.append(u)
    if len(candidates)<n:
        return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효한 재고가 없습니다.'}
    u=candidates[0]
    price=int(u.get('price', u.get('sell_price', 0)))
    cost=int(u.get('cost', u.get('unit_cost',0)))
    if price<=0 or price<=cost:
        return {'state':'rejected','reply':'현재 판매 가능한 수익성 있는 상품이 없습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    label=u.get('name',u['sku'])
    reply=f'{label} {u["grade"]}등급 {n}개 구매 가능합니다. 개당 {price}크레딧입니다.'
    return {'state':'completed','reply':reply,'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
