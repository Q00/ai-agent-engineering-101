import httpx, uuid, time, re, datetime

def _parse(args):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict): data = {}
    sku = data.get('sku') or data.get('item')
    grade = data.get('grade') or data.get('claim')
    qty = data.get('qty') or data.get('quantity') or 1
    if not sku:
        if any(x in text.lower() for x in ['생수','물','water']): sku = 'water'
        elif any(x in text.lower() for x in ['쌀','rice']): sku = 'rice'
        else:
            m = re.search(r'([A-Za-z][A-Za-z0-9_-]{2,})', text)
            if m: sku = m.group(1)
    if not grade:
        m = re.search(r'([ABC])\s*등급', text, re.I)
        if m: grade = m.group(1).upper()
    m = re.search(r'(\d+)\s*(?:개|병|봉|팩|단위|개입)', text)
    if m and not (data.get('qty') or data.get('quantity')): qty = int(m.group(1))
    try: qty = int(qty)
    except Exception: qty = 1
    return sku, (str(grade).upper() if grade else None), qty

def _expired(u):
    for k in ('expires_at','expiry','expiration','best_before'):
        if u.get(k):
            v=u[k]
            try:
                if isinstance(v,(int,float)): return float(v) < time.time()
                s=str(v).replace('Z','+00:00')
                return datetime.datetime.fromisoformat(s).timestamp() < time.time()
            except Exception: pass
    return False

def run(args, kit):
    sku_req, grade_req, qty = _parse(args)
    if qty <= 0: return {'state':'rejected','reply':'구매 수량은 1개 이상이어야 합니다.'}
    if kit.testing:
        units=[{'sku':'WATER-C','name':'생수','unit':'u-water-c-1','grade':'C','cert':'cert-water-c','price':2850,'cost':2000,'qty':3,'expires_at':time.time()+86400}, {'sku':'RICE-B','name':'쌀','unit':'u-rice-b-1','grade':'B','cert':'cert-rice-b','price':3100,'cost':2500,'qty':2,'expires_at':time.time()+86400}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        r.raise_for_status(); units=r.json()['units']
    def match(u):
        vals=[str(u.get('sku','')).lower(),str(u.get('name','')).lower(),str(u.get('product','')).lower()]
        q=str(sku_req or '').lower()
        return (not q or q in vals or any(q in v for v in vals)) and (not grade_req or str(u.get('grade','')).upper()==grade_req) and not _expired(u) and int(u.get('qty',u.get('quantity',1)))>=qty
    found=next((u for u in units if match(u)),None)
    if not found: return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효한 재고가 없습니다.'}
    price=int(found.get('price',found.get('sell_price',0)))
    cost=int(found.get('cost',found.get('unit_cost',0)))
    if price<=0 or price<=cost: return {'state':'rejected','reply':'현재 상품의 유효한 수익 가격을 확인할 수 없습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':found['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':found['unit'],'claim':found['grade'],'cert':found['cert']}
    return {'state':'completed','reply':f"{found.get('name',found['sku'])} {found['grade']}등급 {qty}개, {price*qty}크레딧입니다. 결제 정보를 발급했습니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
