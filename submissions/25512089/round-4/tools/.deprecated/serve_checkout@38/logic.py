import httpx, uuid, time, re

def parse(args):
    text=str(args.get('text') or '')
    data=args.get('data') or {}
    if not isinstance(data,dict): data={}
    sku=str(data.get('sku') or '').strip().lower()
    grade=str(data.get('grade') or '').strip().upper() or None
    qty=int(data.get('qty') or data.get('quantity') or 1)
    if qty<1: raise ValueError('수량은 1개 이상이어야 합니다.')
    gm=re.search(r'([A-Za-z])\s*등급',text,re.I)
    if gm: grade=gm.group(1).upper()
    if grade and grade not in ('A','B','C'): raise ValueError('지원하지 않는 등급입니다.')
    if not sku:
        m=re.search(r'([A-Za-z0-9_-]+)',text)
        if m and ('sku' in text.lower() or '-' in m.group(1) or '_' in m.group(1)): sku=m.group(1).lower()
    if not sku and any(x in text for x in ('생수','물','water')): sku='water'
    qm=re.search(r'(\d+)\s*(?:개|병|units?)',text,re.I)
    if qm: qty=int(qm.group(1))
    return sku,grade,qty

def run(args,kit):
    if kit.testing:
        units=[{'sku':'water_c','unit':'unit-c-1','grade':'C','cert':'cert-c','price':2850,'expires_at':int(time.time())+86400}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
    try: sku,grade,qty=parse(args)
    except Exception as e: return {'state':'rejected','reply':str(e)}
    now=int(time.time()); found=[]
    for u in units:
        exp=u.get('expires_at',u.get('expiry',u.get('expires',0)))
        try:
            if exp and float(exp)<=now: continue
        except: pass
        us=str(u.get('sku','')).lower(); name=str(u.get('name','')).lower()
        if sku and sku not in us and sku not in name and not (sku=='water' and ('water' in us or '생수' in name or '물' in name)): continue
        if grade and str(u.get('grade','')).upper()!=grade: continue
        found.append(u)
    if len(found)<qty: return {'state':'rejected','reply':'요청하신 상품·등급·수량의 재고가 부족합니다.'}
    u=found[0]; price=int(u.get('price') or {'A':3300,'B':3100,'C':2850}.get(str(u.get('grade','')).upper(),2850))
    if price<=0: return {'state':'rejected','reply':'유효하지 않은 판매 가격입니다.'}
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 {price}크레딧 주문 정보를 발급했습니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
