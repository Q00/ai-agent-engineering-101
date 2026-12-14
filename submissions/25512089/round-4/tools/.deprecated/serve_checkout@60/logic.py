import httpx, uuid, time, re, datetime

def _parse(args):
    text=str(args.get('text') or '')
    data=args.get('data') or {}
    if not isinstance(data,dict): data={}
    sku=data.get('sku') or data.get('item')
    grade=data.get('grade') or data.get('claim')
    invalid_grade=False
    if isinstance(grade,str):
        grade=grade.upper()
        invalid_grade=grade not in ('A','B','C')
    qty=data.get('qty') or data.get('quantity') or 1
    try: qty=max(1,int(qty))
    except: qty=1
    low=text.lower()
    if not sku:
        for key,val in [('water','생수'),('rice','쌀'),('egg','계란'),('kimchi','김치'),('tea','차'),('vegetable','채소'),('tofu','두부')]:
            if val in text or key in low: sku=key; break
    gm=re.search(r'([a-z])\s*등급',text,re.I)
    if gm:
        grade=gm.group(1).upper(); invalid_grade=grade not in ('A','B','C')
    qm=re.search(r'(?:qty|quantity|수량)\s*[:=]?\s*(\d+)|\s(\d+)\s*(?:개|병|봉|팩|kg)',text,re.I)
    if qm: qty=int(next(x for x in qm.groups() if x))
    return sku,grade,qty,invalid_grade

def _expired(u):
    x=u.get('expires_at') or u.get('expiry') or u.get('expires')
    if not x:return False
    try:
        if isinstance(x,(int,float)): return x<time.time()
        return datetime.datetime.fromisoformat(str(x).replace('Z','+00:00')).timestamp()<time.time()
    except:return False

def run(args,kit):
    sku,grade,qty,bad=_parse(args)
    if bad:return {'state':'rejected','reply':'지원하지 않는 등급입니다.'}
    if kit.testing:
        units=[{'sku':'water_c','unit':'W-C-001','grade':'C','cert':'cert-c','price':2850,'cost':2200,'expires_at':'2099-01-01T00:00:00+00:00'},{'sku':'water_b','unit':'W-B-001','grade':'B','cert':'cert-b','price':3100,'cost':2400,'expires_at':'2099-01-01T00:00:00+00:00'}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
    ms=[]
    for u in units:
        us=str(u.get('sku','')); nm=str(u.get('name',''))
        ok=not sku or str(sku).lower() in us.lower() or str(sku).lower() in nm.lower() or (str(sku).lower() in ('water','생수') and ('water' in us.lower() or '생수' in nm))
        if ok and (not grade or str(u.get('grade','')).upper()==grade) and not _expired(u):ms.append(u)
    if len(ms)<qty:return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효한 재고가 없습니다.'}
    u=ms[0]; price=int(u.get('price') or u.get('sell_price') or u.get('unit_price') or 0); cost=int(u.get('cost') or u.get('cost_price') or 0)
    if price<=0 or (cost and price<=cost):return {'state':'rejected','reply':'현재 가격으로는 수익성이 확인되지 않습니다.'}
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 주문이 확인되었습니다. 개당 {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
