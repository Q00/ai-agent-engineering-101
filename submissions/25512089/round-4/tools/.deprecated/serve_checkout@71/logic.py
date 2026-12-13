import httpx, uuid, time, re

def _parse(args):
    text=str(args.get('text') or '')
    data=args.get('data') or {}
    sku=data.get('sku') or data.get('item')
    grade=data.get('grade') or data.get('claim')
    qty=data.get('qty') or data.get('quantity') or 1
    if not sku:
        low=text.lower()
        aliases={'생수':'water','물':'water','쌀':'rice','계란':'eggs','달걀':'eggs','김치':'kimchi','차':'tea','두부':'tofu','채소':'vegetables'}
        for k,v in aliases.items():
            if k in text or k in low:
                sku=v; break
    m=re.search(r'([abc])\s*등급',text,re.I)
    if m: grade=m.group(1).upper()
    m=re.search(r'(?:수량|qty|quantity)?\s*(\d+)\s*(?:개|병|봉|팩|kg|단위)?',text,re.I)
    if m:
        try: qty=max(1,int(m.group(1)))
        except: pass
    return sku,grade,qty

def run(args,kit):
    sku,grade,qty=_parse(args)
    if not sku or qty<1: return {'state':'rejected','reply':'상품명과 수량을 확인해 주세요.'}
    if kit.testing:
        units=[{'sku':'water','unit':'water-unit-1','grade':'C','cert':'cert-water-1','price':2850,'expires_at':int(time.time())+86400,'cost':2400}, {'sku':'rice','unit':'rice-unit-1','grade':'B','cert':'cert-rice-1','price':3100,'expires_at':int(time.time())+86400,'cost':2600}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
    now=int(time.time()); matches=[]
    for u in units:
        if str(u.get('sku','')).lower()!=str(sku).lower() and str(sku).lower() not in str(u.get('name','')).lower() and str(u.get('sku','')).lower() not in str(sku).lower(): continue
        if grade and str(u.get('grade','')).upper()!=grade: continue
        exp=u.get('expires_at') or u.get('expiry') or u.get('expires')
        if exp:
            try:
                if isinstance(exp,str): exp=int(exp)
                if exp<=now: continue
            except: pass
        matches.append(u)
    if len(matches)<qty: return {'state':'rejected','reply':'요청하신 상품·등급의 재고가 부족합니다.'}
    u=matches[0]; price=int(u.get('price') or u.get('sell_price') or u.get('catalog_price') or 0)
    cost=int(u.get('cost') or u.get('unit_cost') or 0)
    if price<=0 or price<cost: return {'state':'rejected','reply':'현재 판매 가능한 가격을 확인할 수 없습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 {qty}개를 개당 {price}크레딧에 구매하실 수 있습니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}

def _run(args,kit): return run(args,kit)