import httpx, uuid, time, re

def run(args, kit):
    text=str(args.get('text') or ''); data=args.get('data') or {}
    if not isinstance(data,dict): data={}
    now=int(time.time())
    if kit.testing:
        units=[{'sku':'water-500ml','unit':'u-test-1','grade':'C','cert':'cert-test','expires_at':now+86400,'price':2850,'cost':2200},{'sku':'water-500ml','unit':'u-test-2','grade':'B','cert':'cert-test-b','expires_at':now+86400,'price':3100,'cost':2400}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
    sku=str(data.get('sku') or '').strip().lower(); grade=str(data.get('grade') or '').strip().upper()
    try: qty=int(data.get('qty',1))
    except Exception: qty=1
    if qty!=1: return {'state':'rejected','reply':'현재 주문은 한 번에 1개씩만 처리할 수 있습니다.'}
    low=text.lower()
    if not sku:
        m=re.search(r'\b(?:[a-z]+[-_][a-z0-9_-]+|[a-z]+\d+[a-z0-9_-]*)\b',low)
        if m: sku=m.group(0)
    if not grade:
        m=re.search(r'(?:등급\s*)?([ABC])\s*등급?',text,re.I)
        if m: grade=m.group(1).upper()
    water_intent=any(x in low for x in ('생수','물','water','bottled'))
    if not sku and not water_intent: return {'state':'rejected','reply':'생수 주문만 처리할 수 있습니다.'}
    candidates=[]
    for u in units:
        us=str(u.get('sku','')).lower(); name=str(u.get('name','')).lower(); iswater=('water' in us or '생수' in name or us in ('water','bottled-water'))
        if sku and sku not in us and sku not in name and not (sku in ('생수','물','water') and iswater): continue
        if not sku and not iswater: continue
        if grade and str(u.get('grade','')).upper()!=grade: continue
        exp=u.get('expires_at',u.get('expiry',u.get('expires')))
        try:
            if exp is not None and int(float(exp))<=now: continue
        except Exception: pass
        price=int(u.get('price',u.get('sale_price',u.get('list_price',0)))); cost=int(u.get('cost',u.get('unit_cost',0)))
        if price<=0 or price<=cost: continue
        candidates.append((u,price))
    if not candidates: return {'state':'rejected','reply':'요청하신 유효한 생수 재고가 없습니다.'}
    u,price=candidates[0]
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 1개, {price}크레딧입니다. 결제 정보를 전달드립니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
