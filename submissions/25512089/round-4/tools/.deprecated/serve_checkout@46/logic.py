import httpx, uuid, time, re

def _norm(x):
    return str(x or '').strip().lower()

def _qty(text, data):
    q = (data or {}).get('qty') or (data or {}).get('quantity')
    if q is not None:
        try: return max(1, int(q))
        except: pass
    m = re.search(r'(\d+)\s*(?:개|병|병입|ea|개입)', str(text or ''), re.I)
    return int(m.group(1)) if m else 1

def _grade(text, data):
    g = (data or {}).get('grade')
    if g: return str(g).upper()
    m = re.search(r'(?:등급\s*)?([ABC])\s*등급?', str(text or ''), re.I)
    return m.group(1).upper() if m else None

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    wanted = _norm(data.get('sku') or data.get('item') or text)
    grade = _grade(text, data)
    qty = _qty(text, data)
    if kit.testing:
        units = [
          {'sku':'water','unit':'WAT-C-001','grade':'C','cert':'cert-c','expires_at':'2099-12-31T00:00:00Z','price':2850},
          {'sku':'bottled_water','unit':'WAT-B-001','grade':'B','cert':'cert-b','expires_at':'2099-12-31T00:00:00Z','price':3100}
        ]
    else:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=15)
        r.raise_for_status(); units = r.json()['units']
    now = time.time(); chosen=[]
    for u in units:
        sku=_norm(u.get('sku')); name=_norm(u.get('name') or u.get('product_name'))
        if grade and _norm(u.get('grade')).upper()!=grade: continue
        exp=u.get('expires_at') or u.get('expiry') or u.get('expires')
        if exp:
            try:
                s=str(exp).replace('Z','+00:00')
                import datetime
                if datetime.datetime.fromisoformat(s).timestamp() <= now: continue
            except: pass
        # SKU exact/substring, or ordinary Korean water request
        match = (wanted == sku or wanted in sku or (name and wanted in name) or
                 ('생수' in text and ('water' in sku or 'water' in name or '생수' in name)))
        if match and u.get('unit') and u.get('cert'): chosen.append(u)
    if len(chosen) < qty:
        return {'state':'rejected','reply':'요청하신 상품의 재고 또는 수량이 부족합니다.'}
    u=chosen[0]
    price=int(u.get('sell_price') or u.get('price') or (2850 if str(u.get('grade')).upper()=='C' else 3100))
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 1개를 {price}크레딧에 주문할 수 있습니다. 결제를 진행해 주세요.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}

def _a2a(args, kit):
    return run(args, kit)
