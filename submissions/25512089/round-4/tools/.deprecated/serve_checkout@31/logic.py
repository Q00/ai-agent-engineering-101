import httpx, uuid, time, re

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict):
        data = {}
    if kit.testing:
        units = [{"sku":"water","unit":"WATER-001","grade":"C","cert":"cert-water-1","expires_at":"2099-12-31T00:00:00Z","price":2850,"cost":2000,"qty":5,"name":"생수"},{"sku":"rice","unit":"RICE-001","grade":"B","cert":"cert-rice-1","expires_at":"2099-12-31T00:00:00Z","price":3100,"cost":2200,"qty":2,"name":"쌀"}]
    else:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer ' + kit.token('shop')}, timeout=15)
        r.raise_for_status()
        units = r.json()['units']
    sku = data.get('sku') or data.get('item')
    grade = data.get('grade') or data.get('claim')
    try: qty = int(data.get('qty', data.get('quantity', 1)))
    except: qty = 0
    if not sku:
        low=text.lower()
        aliases={'생수':'water','물':'water','water':'water','쌀':'rice','rice':'rice','계란':'egg','달걀':'egg','김치':'kimchi','차':'tea','두부':'tofu'}
        for k,v in aliases.items():
            if k in low: sku=v; break
    if not grade:
        m=re.search(r'([ABC])\s*등급', text, re.I)
        if m: grade=m.group(1).upper()
    m=re.search(r'(\d+)\s*(?:개|병|봉|팩|단위)', text)
    if m and 'qty' not in data and 'quantity' not in data: qty=int(m.group(1))
    if not sku or qty < 1: return {'state':'rejected','reply':'상품과 수량을 확인해 주세요.'}
    now=time.time(); matches=[]
    for u in units:
        us=str(u.get('sku','')); name=str(u.get('name',''))
        exp=u.get('expires_at') or u.get('expiry') or u.get('expires')
        expired=False
        if exp:
            try: expired=time.mktime(time.strptime(str(exp)[:19],'%Y-%m-%dT%H:%M:%S')) <= now
            except: pass
        if (str(sku).lower()==us.lower() or str(sku).lower() in us.lower() or str(sku).lower() in name.lower()) and (not grade or str(u.get('grade','')).upper()==str(grade).upper()) and not expired and int(u.get('qty',u.get('quantity',1)))>=qty:
            matches.append(u)
    if not matches: return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효한 재고가 없습니다.'}
    u=matches[0]; price=int(u.get('price',u.get('sell_price',0))); cost=int(u.get('cost',u.get('unit_cost',0)))
    if price<=0 or price<=cost: return {'state':'rejected','reply':'현재 해당 상품은 판매 가능한 수익성이 확인되지 않습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 {price}크레딧으로 주문을 진행합니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
