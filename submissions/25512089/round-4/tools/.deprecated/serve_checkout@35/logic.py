import httpx, uuid, time, re
from datetime import datetime, timezone

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict): data = {}
    sku_req = str(data.get('sku') or '').strip()
    combined = (text + ' ' + ' '.join(str(v) for v in data.values())).lower()
    grade_req = str(data.get('grade') or '').upper().strip()
    gm = re.search(r'([abc])\s*등급', text, re.I)
    if gm: grade_req = gm.group(1).upper()
    qm = re.search(r'(\d+)\s*(?:개|병|병입|units?)?', text, re.I)
    try: qty = int(data.get('qty') or (qm.group(1) if qm else 1))
    except Exception: qty = 0
    if qty < 1 or qty > 100:
        return {'state':'rejected','reply':'구매 수량을 확인해 주세요.'}
    if not (sku_req or any(x in combined for x in ('생수','물','water'))):
        return {'state':'rejected','reply':'현재 생수 상품만 취급합니다.'}
    if kit.testing:
        units = [{'sku':'water-500ml','unit':'u-test-1','grade':'C','cert':'cert-test','expires_at':'2099-12-31T00:00:00Z','name':'생수 500ml'}]
    else:
        r = httpx.get(kit.market+'/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=15)
        r.raise_for_status(); units = r.json().get('units', [])
    chosen=[]; now=datetime.now(timezone.utc)
    for u in units:
        sku=str(u.get('sku','')); name=str(u.get('name',''))
        product=(sku+' '+name).lower()
        if not any(x in product for x in ('water','생수','물')): continue
        if sku_req and sku_req.lower() not in sku.lower() and sku_req.lower() not in name.lower(): continue
        grade=str(u.get('grade','')).upper()
        if grade_req and grade != grade_req: continue
        exp=u.get('expires_at') or u.get('expiry') or u.get('expires')
        if exp:
            try:
                dt=datetime.fromisoformat(str(exp).replace('Z','+00:00'))
                if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
                if dt <= now: continue
            except Exception:
                continue
        if not u.get('unit') or not u.get('cert') or not u.get('sku'): continue
        chosen.append(u)
    if len(chosen)<qty:
        return {'state':'rejected','reply':'요청하신 등급 또는 수량의 생수가 재고에 없습니다.'}
    u=chosen[0]; grade=str(u['grade']).upper(); price={'A':3300,'B':3100,'C':2850}.get(grade)
    if price is None: return {'state':'rejected','reply':'지원하지 않는 상품 등급입니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name','생수')} {grade}등급 {price}크레딧입니다. 결제용 checkout을 보내드립니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
