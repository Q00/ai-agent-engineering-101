import httpx, time, uuid, re

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict): data = {}
    if kit.testing:
        units = [{"sku":"water","unit":"생수","grade":"C","cert":"cert-water-c","price":2850,"expires_at":int(time.time())+86400,"available":True}, {"sku":"rice","unit":"쌀","grade":"B","cert":"cert-rice-b","price":3100,"expires_at":int(time.time())+86400,"available":True}]
    else:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer ' + kit.token('shop')}, timeout=15)
        r.raise_for_status()
        units = r.json()['units']
    raw = (text + ' ' + str(data.get('sku') or '') + ' ' + str(data.get('item') or '')).lower()
    requested_grade = None
    m = re.search(r'([abc])\\s*등급', raw, re.I)
    if m: requested_grade = m.group(1).upper()
    aliases = {'생수':['water','생수','물','bottled water'], '쌀':['rice','쌀']}
    candidates=[]
    for u in units:
        if not u.get('available', True): continue
        exp=u.get('expires_at', u.get('expiry', u.get('expires'))) 
        if exp is not None:
            try:
                if isinstance(exp,str): exp=int(exp)
                if float(exp) <= time.time(): continue
            except Exception: pass
        sku=str(u.get('sku','')).lower(); unit=str(u.get('unit','')).lower()
        if data.get('sku') and sku != str(data['sku']).lower(): continue
        matched = any(a in raw for a in aliases.get(unit,[]) + [sku])
        if not matched and not data.get('sku'): continue
        if requested_grade and str(u.get('grade','')).upper()!=requested_grade: continue
        candidates.append(u)
    if not candidates:
        return {'state':'rejected','reply':'죄송합니다. 요청하신 상품이나 등급의 유효한 재고가 없습니다.'}
    u=candidates[0]
    price=int(u.get('price', u.get('sell_price', 0)))
    if price <= 0: return {'state':'rejected','reply':'현재 판매 가격을 확인할 수 없습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u['unit']} {u['grade']}등급 1개, {price}크레딧입니다. 결제 정보를 발급했습니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}