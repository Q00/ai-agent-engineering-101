import httpx, uuid, time, re

def run(args, kit):
    text=str(args.get('text') or ''); data=args.get('data') or {}; data=data if isinstance(data,dict) else {}
    sku_req=data.get('sku') or data.get('item'); grade=data.get('grade') or data.get('claim'); qty=data.get('qty') or data.get('quantity') or 1
    try: qty=int(qty)
    except: qty=1
    if qty<1: return {'state':'rejected','reply':'수량은 1개 이상이어야 합니다.'}
    if not grade:
        m=re.search(r'([ABC])\s*등급',text,re.I); grade=m.group(1).upper() if m else None
    m=re.search(r'(?:[xX*]|\s)(\d+)\s*(?:개|병|봉|팩|알)?',text)
    if m and not data.get('qty') and not data.get('quantity'): qty=int(m.group(1))
    if kit.testing:
        units=[{'sku':'water','unit':'unit-1','grade':'C','cert':'cert-1','cost':2000,'expires_at':time.time()+864000,'name':'생수'}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json().get('units',[])
    now=time.time(); matches=[]
    for u in units:
        if not isinstance(u,dict): continue
        exp=u.get('expires_at',u.get('expiry'))
        try:
            if exp is not None and float(exp)<now: continue
        except: pass
        sku=str(u.get('sku','')); name=str(u.get('name','')); low=text.lower()
        if sku_req:
            if sku!=str(sku_req): continue
        elif not ((sku.lower() and sku.lower() in low) or (name.lower() and name.lower() in low) or (('생수' in text or '물' in text) and ('생수' in name or '물' in name))): continue
        if grade and str(u.get('grade','')).upper()!=str(grade).upper(): continue
        matches.append(u)
    if len(matches)<qty: return {'state':'rejected','reply':'요청하신 상품의 유효한 재고가 부족합니다.'}
    u=matches[0]; actual_grade=str(u.get('grade','')).upper(); price={'C':2850,'B':3100,'A':3400}.get(actual_grade,int(u.get('price',u.get('sell_price',0)) or 0)); cost=int(u.get('cost',u.get('unit_cost',0)) or 0)
    if price<=cost: return {'state':'rejected','reply':'현재 판매 가능한 수익성 있는 상품이 없습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name',u['sku'])} {actual_grade}등급 {price}크레딧입니다. 결제용 인증을 발급했습니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
