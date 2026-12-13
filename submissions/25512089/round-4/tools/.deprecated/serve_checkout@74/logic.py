import httpx, uuid, time, re

def run(args, kit):
    text=str(args.get('text') or '')
    data=args.get('data') or {}
    if not isinstance(data,dict): data={}
    sku=str(data.get('sku') or '').strip()
    grade=str(data.get('grade') or '').strip().upper()
    qty=int(data.get('qty') or data.get('quantity') or 1)
    if qty<1: qty=1
    if not grade:
        m=re.search(r'([ABC])\s*등급?',text,re.I)
        if m: grade=m.group(1).upper()
    if not data.get('qty') and not data.get('quantity'):
        m=re.search(r'(\d+)\s*(?:개|병|봉|팩)',text)
        if m: qty=int(m.group(1))
    if not sku:
        m=re.search(r'\b([A-Za-z][A-Za-z0-9_.:-]{2,})\b',text)
        if m: sku=m.group(1)
    if kit.testing:
        units=[{'sku':'WATER-500','name':'생수','unit':'unit-1','grade':'C','cert':'cert-1','quantity':2,'price':2850,'cost':2400,'expires_at':int(time.time())+86400}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        r.raise_for_status(); units=r.json()['units']
    now=int(time.time())
    for u in units:
        name=str(u.get('name') or u.get('product_name') or u.get('item') or '')
        us=str(u.get('sku') or '')
        textmatch=(not sku and ('생수' in text or '물' in text) and ('water' in us.lower() or '생수' in name or '물' in name))
        skumatch=bool(sku and (sku.lower()==us.lower() or sku.lower() in name.lower() or name.lower() in sku.lower()))
        if not (textmatch or skumatch): continue
        if grade and str(u.get('grade','')).upper()!=grade: continue
        exp=u.get('expires_at') or u.get('expiry')
        if exp and str(exp).isdigit() and int(exp)<=now: continue
        if int(u.get('quantity',u.get('qty',0)) or 0)<qty: continue
        price=int(u.get('price',u.get('sale_price',0)) or 0)
        cost=int(u.get('cost',u.get('unit_cost',0)) or 0)
        if price<=cost or price<=0: continue
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
        return {'state':'completed','reply':f"{name or us} {u['grade']}등급 {price}크레딧 구매 가능합니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
    return {'state':'rejected','reply':'요청하신 조건의 유효한 재고가 없습니다.'}

def test(run, kit):
    a=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit)
    assert a['state']=='completed'
    assert a['data']['checkout_jwt']
    b=run({'text':'','data':{'sku':'WATER-500','grade':'C','qty':1},'task_id':'structured'},kit)
    assert b['state']=='completed'
    c=run({'text':'생수 A등급 1개 구매','data':{},'task_id':'bad'},kit)
    assert c['state']=='rejected'
