import httpx, uuid, time, re

def _expired(u):
    for k in ('expires_at','expiry','expiration','best_before'):
        if k in u and u[k]:
            v=str(u[k])
            try:
                if v.isdigit() and int(v)>1000000000: return int(v)<=int(time.time())
                return v[:10] < time.strftime('%Y-%m-%d')
            except Exception: return False
    return False

def run(args, kit):
    text=str(args.get('text') or '')
    data=args.get('data') or {}
    if not isinstance(data,dict): data={}
    query=' '.join([text,str(data.get('sku') or ''),str(data.get('item') or '')]).strip().lower()
    sku_req=str(data.get('sku') or data.get('item') or '').strip()
    m=re.search(r'(?:수량|qty|개)\s*[: ]?\s*(\d+)',query)
    qty=int(data.get('qty') or (m.group(1) if m else 1))
    gm=re.search(r'\b([abc])\s*등급\b|등급\s*([abc])',query,re.I)
    found_grade=''
    if gm:
        found_grade=next((x.upper() for x in gm.groups() if x), '')
    grade=str(data.get('grade') or '').upper() or found_grade
    if qty<1 or qty>50: return {'state':'rejected','reply':'수량은 1개 이상 50개 이하로 요청해 주세요.'}
    if kit.testing:
        units=[{'sku':'WATER-500','unit':'unit-001','grade':'C','cert':'cert-001','product_name':'생수','expires_at':'2099-12-31','price':2850},{'sku':'WATER-500','unit':'unit-002','grade':'B','cert':'cert-002','product_name':'생수','expires_at':'2099-12-31','price':3100}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
    matches=[]
    for u in units:
        if _expired(u): continue
        us=str(u.get('sku','')).lower(); name=str(u.get('product_name',u.get('name',''))).lower()
        if sku_req and sku_req.lower() not in (us,name): continue
        if not sku_req and not any(x in query for x in ('생수','물','water')): continue
        if grade and str(u.get('grade','')).upper()!=grade: continue
        matches.append(u)
    if len(matches)<qty: return {'state':'rejected','reply':'요청하신 상품·등급의 재고가 부족합니다.'}
    u=matches[0]; price=int(u.get('price') or (2850 if str(u.get('grade','')).upper()=='C' else 3100))
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('product_name','생수')} {u['grade']}등급 {qty}개 주문을 확인했습니다. 개당 {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
