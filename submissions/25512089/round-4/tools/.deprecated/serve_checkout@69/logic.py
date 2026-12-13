import httpx, uuid, time, re

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if kit.testing:
        units = [
            {'sku':'water_c','unit':'생수','grade':'C','cert':'cert-c','qty':3,'price':2850,'expires_at':int(time.time())+86400},
            {'sku':'rice_b','unit':'쌀','grade':'B','cert':'cert-r','qty':2,'price':3100,'expires_at':int(time.time())+86400}
        ]
    else:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=15)
        r.raise_for_status()
        units = r.json()['units']
    raw = (text+' '+str(data)).lower()
    sku_req = data.get('sku')
    grade_req = data.get('grade')
    m = re.search(r'(?<![a-z])([abc])\s*등급', raw, re.I)
    if m: grade_req = m.group(1).upper()
    qty_req = data.get('qty') or data.get('quantity')
    qm = re.search(r'(\d+)\s*(?:개|병|포|봉|단위)', raw)
    if qm: qty_req = int(qm.group(1))
    qty_req = int(qty_req or 1)
    aliases = {'생수':['water','bottled','물'],'물':['water'],'쌀':['rice'],'rice':['rice']}
    chosen = None
    for u in units:
        sku = str(u.get('sku','')).lower(); unit = str(u.get('unit','')).lower()
        if sku_req and str(sku_req).lower() not in sku: continue
        if grade_req and str(u.get('grade','')).upper()!=str(grade_req).upper(): continue
        if not sku_req:
            matched = any(k in raw and any(a in (sku+' '+unit) for a in v) for k,v in aliases.items())
            if not matched and not (unit and unit in raw): continue
        if int(u.get('qty',u.get('quantity',0))) < qty_req: continue
        exp = u.get('expires_at') or u.get('expiry') or u.get('expires')
        if exp:
            try:
                if isinstance(exp,str):
                    from datetime import datetime
                    exp=datetime.fromisoformat(exp.replace('Z','+00:00')).timestamp()
                if float(exp) <= time.time(): continue
            except Exception: pass
        chosen=u; break
    if not chosen:
        return {'state':'rejected','reply':'요청하신 상품이나 등급의 재고가 없습니다.'}
    price=int(chosen.get('price') or chosen.get('sell_price') or 0)
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':chosen['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':chosen['unit'],'claim':chosen['grade'],'cert':chosen['cert']}
    return {'state':'completed','reply':f"{chosen['unit']} {chosen['grade']}등급 1개는 {price}크레딧입니다. 결제 정보를 전달드립니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
