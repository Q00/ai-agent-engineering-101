import httpx, uuid, time, re

def _parse(args):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    sku = data.get('sku')
    grade = data.get('grade') or data.get('claim')
    qty = int(data.get('qty') or data.get('quantity') or 1)
    if not sku:
        m = re.search(r'\b([A-Za-z0-9_-]{2,})\b', text)
        if m and m.group(1).lower() not in ('buy','want','please'):
            sku = m.group(1)
    for k,v in [('C','C'),('B','B'),('A','A')]:
        if re.search(r'등급\s*'+k+r'|grade\s*'+k, text, re.I): grade=v
    m = re.search(r'(\d+)\s*(?:개|병|병개|개입|units?)', text, re.I)
    if m: qty=int(m.group(1))
    if not sku and any(x in text for x in ('생수','물','water')): sku='water'
    if not sku and any(x in text for x in ('쌀','rice')): sku='rice'
    return sku, grade, max(1,qty)

def _match(u, sku):
    if not sku:return False
    s=str(sku).lower()
    vals=[str(u.get(k,'')).lower() for k in ('sku','name','product','item','unit')]
    return any(s==v or s in v or v in s for v in vals)

def run(args, kit):
    sku, grade, qty = _parse(args)
    if kit.testing:
        units=[{'sku':'WATER-C','name':'생수','unit':'u-water-c-1','grade':'C','cert':'cert-water-c','price':2850,'expires_at':'2099-12-31'}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        r.raise_for_status(); units=r.json()['units']
    now=int(time.time()); chosen=[]
    for u in units:
        if not _match(u,sku): continue
        if grade and str(u.get('grade','')).upper()!=grade.upper(): continue
        exp=u.get('expires_at') or u.get('expiry') or u.get('expires')
        if exp:
            try:
                if isinstance(exp,(int,float)) and exp < now: continue
                if isinstance(exp,str) and exp[:10] < time.strftime('%Y-%m-%d'): continue
            except Exception: pass
        chosen.append(u)
    if len(chosen)<qty:
        return {'state':'rejected','reply':'요청하신 상품·등급의 재고가 부족하거나 상품을 찾을 수 없습니다.'}
    u=chosen[0]
    price=int(u.get('price') or u.get('sell_price') or u.get('unit_price') or 0)
    if price<=0: return {'state':'rejected','reply':'현재 판매 가격이 확인되지 않아 주문을 받을 수 없습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 1개, {price}크레딧입니다. 결제 정보를 전달합니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}