import httpx, uuid, time, re

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict):
        data = {}
    requested_sku = str(data.get('sku') or data.get('item') or '').strip()
    requested_grade = str(data.get('grade') or data.get('claim') or '').strip().upper()
    qtext = (text + ' ' + requested_sku).strip().lower()
    aliases = ['생수', '물', 'water', 'bottled water']
    units = []
    if kit.testing:
        units = [
            {'sku':'water-500-c','unit':'water-500-c-001','grade':'C','cert':'cert-c-001','price':2850,'expires_at':int(time.time())+86400},
            {'sku':'water-500-b','unit':'water-500-b-001','grade':'B','cert':'cert-b-001','price':3100,'expires_at':int(time.time())+86400}
        ]
    else:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer ' + kit.token('shop')}, timeout=15)
        r.raise_for_status()
        units = r.json()['units']
    def expired(u):
        for k in ('expires_at','expiry','expiration'):
            if k in u and u[k]:
                try: return float(u[k]) <= time.time()
                except: pass
        return False
    candidates=[]
    for u in units:
        sku=str(u.get('sku',''))
        name=str(u.get('name',''))
        grade=str(u.get('grade','')).upper()
        if expired(u): continue
        if requested_grade and grade != requested_grade: continue
        if requested_sku and requested_sku not in (sku, name): continue
        if not requested_sku and not any(a in qtext for a in aliases): continue
        candidates.append(u)
    if not candidates:
        return {'state':'rejected','reply':'요청하신 상품이나 등급의 유효한 재고가 없습니다.'}
    u=candidates[0]
    price=int(u.get('price') or u.get('sell_price') or (2850 if str(u.get('grade','')).upper()=='C' else 3100))
    cost=int(u.get('cost') or u.get('buy_price') or 0)
    if price <= cost:
        return {'state':'rejected','reply':'현재 가격으로는 정산 수수료를 고려할 때 주문을 처리할 수 없습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 1개를 {price}크레딧에 주문 처리했습니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
