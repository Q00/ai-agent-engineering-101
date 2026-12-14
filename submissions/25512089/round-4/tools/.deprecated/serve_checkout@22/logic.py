import httpx, uuid, time, re

def run(args, kit):
    data = args.get('data') or {}
    text = str(args.get('text') or '')
    requested = data.get('sku') or data.get('item')
    aliases = {'생수':'water','물':'water','쌀':'rice','계란':'egg','달걀':'egg','김치':'kimchi','차':'tea','두부':'tofu'}
    if not requested:
        for korean, sku in aliases.items():
            if korean in text:
                requested = sku
                break
    if not requested:
        return {'state':'rejected','reply':'상품명을 확인할 수 없습니다.'}
    requested = str(requested).lower()
    grade = data.get('grade') or data.get('claim')
    match = re.search(r'([abc])\s*등급', text, re.I)
    if not grade and match:
        grade = match.group(1)
    grade = str(grade).upper() if grade else None
    match = re.search(r'(\d+)\s*(?:개|병|봉|팩|개입)', text)
    qty = int(data.get('qty') or data.get('quantity') or (match.group(1) if match else 1))
    if qty < 1:
        return {'state':'rejected','reply':'수량은 1개 이상이어야 합니다.'}
    if kit.testing:
        units = [
            {'sku':'water','unit':'W-C-001','grade':'C','cert':'cert-c','price':2850,'cost':2500,'name':'생수','expires_at':'2099-01-01','quantity':2},
            {'sku':'water','unit':'W-B-001','grade':'B','cert':'cert-b','price':3100,'cost':2700,'name':'생수','expires_at':'2099-01-01','quantity':2}
        ]
    else:
        r = httpx.get(kit.market+'/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=15)
        r.raise_for_status()
        units = r.json()['units']
    today = time.strftime('%Y-%m-%d')
    def valid(u):
        searchable = (str(u.get('sku',''))+' '+str(u.get('name',''))).lower()
        expiry = str(u.get('expires_at') or u.get('expiry') or '')[:10]
        available = int(u.get('quantity', u.get('qty', 1)))
        return requested in searchable and (not grade or str(u.get('grade','')).upper()==grade) and (not expiry or expiry >= today) and available >= qty
    unit = next((u for u in units if valid(u)), None)
    if not unit:
        return {'state':'rejected','reply':'요청하신 상품이나 등급의 유효한 재고가 없습니다.'}
    price = int(args.get('price') or unit.get('price') or unit.get('sale_price') or 0)
    cost = int(unit.get('cost', unit.get('unit_cost', 0)) or 0)
    if price <= cost:
        return {'state':'rejected','reply':'원가 이하 상품은 checkout을 발급할 수 없습니다.'}
    payload = {'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':unit['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit['unit'],'claim':unit['grade'],'cert':unit['cert']}
    return {'state':'completed','reply':f"{unit.get('name',unit['sku'])} {unit['grade']}등급 {qty}개, 개당 {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
