import httpx, uuid, time, re

def _norm(s):
    return str(s or '').strip().lower().replace(' ','').replace('-','')

def _parse(args):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict): data = {}
    sku = data.get('sku') or data.get('item')
    grade = data.get('grade') or data.get('claim')
    qty = data.get('qty') or data.get('quantity') or 1
    try: qty = int(qty)
    except: qty = 1
    if not sku:
        m = re.search(r'\b([A-Za-z]{2,}[\-_]?[A-Za-z0-9_-]*)\b', text)
        if m and _norm(m.group(1)) not in ('c','b','a'): sku = m.group(1)
        if any(x in text for x in ('생수','물','bottledwater')): sku = 'WATER'
        elif '쌀' in text or 'rice' in text: sku = 'RICE'
        elif '계란' in text or '달걀' in text or 'egg' in text: sku = 'EGG'
        elif '김치' in text or 'kimchi' in text: sku = 'KIMCHI'
    if not grade:
        m = re.search(r'(?:등급|grade)?\s*([ABC])(?:등급)?', text, re.I)
        if m: grade = m.group(1).upper()
    if not data.get('qty') and not data.get('quantity'):
        m = re.search(r'(\d+)\s*(?:개|병|팩|포대|kg|개입)', text, re.I)
        if m: qty = int(m.group(1))
    return sku, grade.upper() if grade else None, qty

def _expired(u):
    exp = u.get('expires_at') or u.get('expiry') or u.get('expires')
    if not exp: return False
    try:
        if isinstance(exp,(int,float)): return exp < time.time()
        from datetime import datetime
        x = str(exp).replace('Z','+00:00')
        return datetime.fromisoformat(x).timestamp() < time.time()
    except: return False

def run(args, kit):
    sku, grade, qty = _parse(args)
    if qty < 1 or not sku: return {'state':'rejected','reply':'상품명과 수량을 확인해 주세요.'}
    if kit.testing:
        units=[{'sku':'WATER','unit':'water-unit-1','grade':'C','cert':'cert-water-1','price':2850,'cost':2500,'qty':5,'expires_at':'2099-01-01T00:00:00Z'}, {'sku':'RICE','unit':'rice-unit-1','grade':'B','cert':'cert-rice-1','price':3100,'cost':2800,'qty':2,'expires_at':'2099-01-01T00:00:00Z'}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        r.raise_for_status(); units=r.json()['units']
    want=_norm(sku)
    matches=[]
    for u in units:
        us=_norm(u.get('sku'))
        name=_norm(u.get('name') or u.get('product_name'))
        if not (want==us or want in us or (name and (want in name or name in want))): continue
        if grade and str(u.get('grade','')).upper()!=grade: continue
        if _expired(u): continue
        avail=int(u.get('qty',u.get('quantity',1)) or 0)
        if avail>=qty: matches.append(u)
    if not matches: return {'state':'rejected','reply':'요청하신 상품의 재고·등급·수량을 확인할 수 없습니다.'}
    u=matches[0]
    price=int(args.get('price') or u.get('sell_price') or u.get('price') or 0)
    cost=int(u.get('cost') or u.get('unit_cost') or 0)
    if price<=0 or price<=cost: return {'state':'rejected','reply':'현재 판매가가 원가보다 낮아 주문을 진행할 수 없습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 {qty}개 주문을 확인했습니다. 결제 checkout을 진행해 주세요.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
