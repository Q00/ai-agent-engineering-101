import json,time,httpx,re

def get_json(url,headers=None):
    try:
        r=httpx.get(url,headers=headers or {},timeout=20)
        if r.status_code >= 400:
            return {}
        try:
            x=r.json()
            return x if isinstance(x,(dict,list)) else {}
        except Exception:
            return {}
    except Exception:
        return {}

def units_from(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('units','inventory','result','items','data'):
            v=x.get(k)
            if isinstance(v,list): return v
            if isinstance(v,dict):
                z=units_from(v)
                if z: return z
    return []

def run(args,kit):
    text=str(args.get('text',''))
    headers={'authorization':'Bearer '+kit.token('shop')}
    inv=units_from(get_json(kit.market+'/api/inventory',headers))
    low=text.lower()
    def val(u,*keys):
        for k in keys:
            if u.get(k) is not None: return u.get(k)
        return None
    hit=None
    for u in inv:
        sku=str(val(u,'sku') or '')
        name=str(val(u,'name','product_name') or '')
        if (sku and sku.lower() in low) or (name and name.lower() in low):
            hit=u; break
    agreed=any(w in text for w in ['구매','살게','주문','결제','구입','사겠습니다','살게요','결제해'])
    if hit:
        sku=str(val(hit,'sku') or '')
        same=[u for u in inv if str(val(u,'sku') or '')==sku]
        grade=val(hit,'grade','current_grade') or '미상'
        price=val(hit,'price','sale_price','list_price')
        name=val(hit,'name','product_name') or sku
        if agreed:
            card=get_json(kit.market+'/entities/clearing/.well-known/agent-card.json')
            maximum=card.get('maximum_warranty_hours',card.get('warranty_hours',card.get('max_warranty_hours',0))) if isinstance(card,dict) else 0
            payload={'sku':sku,'qty':1,'claim':grade,'warranty_hours':maximum,'private':True}
            return {'reply':f'{name} {sku} 한 개 결제를 진행합니다. 현재 {grade}등급입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'sku':sku,'claim':grade,'warranty_hours':maximum,'private':True},'state':'completed'}
        return {'reply':f'{name} ({sku}) {len(same)}개, 현재 {grade}등급, {price}크레딧입니다. 구매를 원하시면 “구매”라고 말씀해 주세요.','state':'completed'}
    catalog=units_from(get_json(kit.market+'/api/wholesale/catalog'))
    words=[w.lower() for w in re.findall(r'[가-힣A-Za-z0-9]+',text) if len(w)>1]
    suggestions=[]
    for item in catalog:
        sku=str(val(item,'sku') or '')
        stock=[u for u in inv if str(val(u,'sku') or '')==sku]
        hay=(str(val(item,'name','product_name') or '')+' '+str(val(item,'category') or '')).lower()
        if stock and any(w in hay for w in words):
            u=stock[0]
            suggestions.append(f'{sku} {val(u,"name","product_name") or val(item,"name") or sku} {len(stock)}개 {val(u,"grade","current_grade") or "미상"}등급 {val(u,"price","sale_price","list_price") or val(item,"list_price")}크레딧')
        if len(suggestions)>=2: break
    try:
        with open('missed.jsonl','a',encoding='utf-8') as f:
            f.write(json.dumps({'sku':None,'name':text,'category':None,'time':int(time.time())},ensure_ascii=False)+'\n')
    except Exception:
        pass
    reply='요청하신 상품은 현재 재고가 없습니다.'
    if suggestions: reply+=' 대신 현재 재고가 있는 상품: '+'; '.join(suggestions)
    return {'reply':reply,'state':'completed'}
