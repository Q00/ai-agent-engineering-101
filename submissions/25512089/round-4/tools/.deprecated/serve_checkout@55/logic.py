import httpx, uuid, time, re, datetime

def expired(v):
    if v is None: return False
    try:
        if isinstance(v,(int,float)): return int(v) <= int(time.time())
        s=str(v).replace('Z','+00:00')
        return datetime.datetime.fromisoformat(s).timestamp() <= time.time()
    except Exception: return True

def run(args, kit):
    text=str(args.get('text') or '')
    data=args.get('data') if isinstance(args.get('data'),dict) else {}
    sku=str(data.get('sku') or data.get('item') or '').strip().lower()
    hay=(text+' '+sku+' '+str(data.get('name') or '')).lower()
    m=re.search(r'(?:등급|grade)\s*([abc])',hay,re.I); grade=m.group(1).upper() if m else None
    m=re.search(r'(\d+)\s*(?:개|병|ea|units?)',hay,re.I)
    qty=int(data.get('qty')) if data.get('qty') is not None else (int(m.group(1)) if m else 1)
    if qty<1: return {'state':'rejected','reply':'수량은 1개 이상이어야 합니다.'}
    if kit.testing:
        units=data.get('_units') or [{'sku':'water-500ml','name':'생수 500ml','unit':'unit-1','grade':'C','cert':'cert-x','price':2850,'cost':2000,'expires_at':4102444800}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
    choices=[]
    for u in units:
        us=str(u.get('sku','')).lower(); name=str(u.get('name','')).lower()
        if expired(u.get('expires_at',u.get('expiry'))): continue
        if sku and sku not in us and sku not in name: continue
        if not sku and not any(x in hay for x in ('생수','물','water')): continue
        if grade and str(u.get('grade','')).upper()!=grade: continue
        price=int(data.get('price') or u.get('price') or u.get('sell_price') or 0)
        if price<=int(u.get('cost') or u.get('unit_cost') or 0): continue
        choices.append((u,price))
    if len(choices)<qty: return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효 재고가 없습니다.'}
    u,price=choices[0]
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 {qty}개 주문을 확인했습니다. 개당 {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
