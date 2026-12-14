import httpx, uuid, time, re

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict):
        data = {}
    if kit.testing:
        units = [
            {'sku':'WATER-C','unit':'water-unit-1','grade':'C','cert':'cert-c','price':2850,'expires_at':int(time.time())+86400,'name':'생수'},
            {'sku':'WATER-B','unit':'water-unit-2','grade':'B','cert':'cert-b','price':3100,'expires_at':int(time.time())+86400,'name':'생수'},
            {'sku':'RICE-C','unit':'rice-unit-1','grade':'C','cert':'rice-cert','price':4200,'expires_at':int(time.time())+86400,'name':'쌀'}]
    else:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer ' + kit.token('shop')}, timeout=15)
        r.raise_for_status()
        units = r.json()['units']
    now = int(time.time())
    sku = str(data.get('sku') or '').strip()
    requested_grade = str(data.get('grade') or '').strip().upper()
    try: qty = max(1, int(data.get('qty') or data.get('quantity') or 1))
    except Exception: qty = 1
    if not sku:
        m = re.search(r'\b([A-Za-z][A-Za-z0-9_-]*)\b', text)
        if m and any(u.get('sku','').lower() == m.group(1).lower() for u in units): sku = m.group(1)
    gm = re.search(r'([ABC])\s*등급', text, re.I)
    if gm: requested_grade = gm.group(1).upper()
    qm = re.search(r'(\d+)\s*(?:개|병|포|봉|단위)', text)
    if qm: qty = max(1, int(qm.group(1)))
    candidates=[]
    for u in units:
        if u.get('expires_at') is not None and int(u['expires_at']) <= now: continue
        usku=str(u.get('sku',''))
        uname=str(u.get('name',''))
        match = bool(sku and usku.lower()==sku.lower())
        if not match and not sku and (uname and uname in text or any(x in text for x in ('생수','물','쌀','달걀','계란','김치','차','두부'))): match=True
        if not match and sku and (sku.lower() in usku.lower() or usku.lower() in sku.lower()): match=True
        if not match: continue
        if requested_grade and str(u.get('grade','')).upper()!=requested_grade: continue
        candidates.append(u)
    if len(candidates) < qty:
        return {'state':'rejected','reply':'요청하신 상품, 등급 또는 수량의 유효한 재고가 없습니다.'}
    u=candidates[0]
    price=int(u.get('price') or u.get('sell_price') or 0)
    if price <= 0: return {'state':'rejected','reply':'판매 가격이 확인되지 않아 주문을 진행할 수 없습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 {price}크레딧으로 주문 가능합니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
