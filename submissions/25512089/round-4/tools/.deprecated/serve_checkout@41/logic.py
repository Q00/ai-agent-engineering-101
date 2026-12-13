import httpx, time, uuid, re


def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict):
        data = {}
    if kit.testing:
        units = [{
            'unit':'unit-test-1','sku':'WATER-C','grade':'C','cert':'cert-test',
            'name':'생수','price':2850,'expires_at':int(time.time())+86400
        }, {
            'unit':'unit-test-2','sku':'RICE-B','grade':'B','cert':'cert-rice',
            'name':'쌀','price':3100,'expires_at':int(time.time())+86400
        }]
    else:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer ' + kit.token('shop')}, timeout=15)
        r.raise_for_status()
        units = r.json()['units']
    sku = str(data.get('sku') or '').strip()
    requested_grade = str(data.get('grade') or '').strip().upper()
    qty = int(data.get('qty') or 1)
    if qty != 1:
        return {'state':'rejected','reply':'현재 주문은 한 번에 1개씩 처리합니다.'}
    if not sku:
        for candidate in units:
            csku = str(candidate.get('sku',''))
            cname = str(candidate.get('name') or candidate.get('product') or '')
            aliases = [csku, cname]
            if any(x and (x.lower() in text.lower() or x.lower() == text.lower()) for x in aliases):
                sku = csku
                break
        if not sku and any(x in text for x in ['생수','물','water']):
            sku = next((str(u.get('sku')) for u in units if 'water' in str(u.get('sku','')).lower() or '생수' in str(u.get('name','')) or '물' in str(u.get('name',''))), '')
        if not sku and any(x in text for x in ['쌀','rice']):
            sku = next((str(u.get('sku')) for u in units if 'rice' in str(u.get('sku','')).lower() or '쌀' in str(u.get('name',''))), '')
    m = re.search(r'\b([ABC])\s*등급', text, re.I)
    if m:
        requested_grade = m.group(1).upper()
    now = int(time.time())
    selected = None
    for u in units:
        if str(u.get('sku','')).lower() != sku.lower():
            continue
        if requested_grade and str(u.get('grade','')).upper() != requested_grade:
            continue
        exp = u.get('expires_at', u.get('expiry', u.get('expires'))) 
        if exp is not None:
            try:
                if isinstance(exp, str):
                    from datetime import datetime
                    exp = int(datetime.fromisoformat(exp.replace('Z','+00:00')).timestamp())
                if int(exp) <= now: continue
            except Exception: pass
        selected = u; break
    if not selected:
        return {'state':'rejected','reply':'요청하신 상품 또는 등급의 유효한 재고가 없습니다.'}
    price = int(selected.get('price') or selected.get('sell_price') or 0)
    if price <= 0:
        return {'state':'rejected','reply':'상품 가격을 확인할 수 없습니다.'}
    payload = {'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':selected['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':selected['unit'],'claim':selected['grade'],'cert':selected['cert']}
    return {'state':'completed','reply':'주문을 확인했습니다. 결제용 checkout 정보를 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
