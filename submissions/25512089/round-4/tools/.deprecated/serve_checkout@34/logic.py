import httpx, uuid, time, re

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict): data = {}
    req = (text + ' ' + ' '.join(str(v) for v in data.values())).lower()
    sku_req = str(data.get('sku') or '').strip()
    grade_req = str(data.get('grade') or '').upper().strip()
    m = re.search(r'([abc])\s*등급', text, re.I)
    if m: grade_req = m.group(1).upper()
    qm = re.search(r'(\d+)\s*(?:개|병|병입|units?)?', text, re.I)
    qty = int(data.get('qty') or (qm.group(1) if qm else 1))
    if qty < 1 or qty > 100: return {'state':'rejected','reply':'구매 수량을 확인해 주세요.'}
    if not (sku_req or any(x in req for x in ['생수','물','water'])):
        return {'state':'rejected','reply':'현재 생수 상품만 취급합니다.'}
    if kit.testing:
        units = [{'sku':'water-500ml','unit':'u-test-1','grade':'C','cert':'cert-test','expires_at':'2099-12-31T00:00:00Z','name':'생수'}]
    else:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=15)
        r.raise_for_status(); units = r.json()['units']
    now = time.time(); chosen=[]
    for u in units:
        sku=str(u.get('sku','')); name=str(u.get('name',''))
        if sku_req and sku_req.lower() not in sku.lower() and sku_req.lower() not in name.lower(): continue
        if not sku_req and not any(x in (sku+' '+name).lower() for x in ['water','생수','물']): continue
        g=str(u.get('grade','')).upper()
        if grade_req and g != grade_req: continue
        exp=u.get('expires_at') or u.get('expiry') or u.get('expires')
        if exp:
            try:
                if exp.replace('Z','+00:00') and __import__('datetime').datetime.fromisoformat(exp.replace('Z','+00:00')).timestamp() <= now: continue
            except Exception: pass
        chosen.append(u)
    if len(chosen) < qty: return {'state':'rejected','reply':'요청하신 등급 또는 수량의 생수가 재고에 없습니다.'}
    u=chosen[0]; grade=str(u.get('grade','C')).upper(); price={'A':3300,'B':3100,'C':2850}.get(grade,2850)
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name','생수')} {grade}등급 {price}크레딧 상품입니다. 결제용 checkout을 보내드립니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
