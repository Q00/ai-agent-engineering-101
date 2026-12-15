import json,time,re,httpx

def get(path,headers=None):
    try:
        r=httpx.get(path,headers=headers or {},timeout=20)
        if r.status_code>=400:return {}
        x=r.json()
        return x
    except Exception:return {}

def items(x):
    if isinstance(x,list):return x
    if isinstance(x,dict):
        for k in ('units','inventory','items','products','data','result'):
            if k in x:
                y=items(x[k])
                if y:return y
    return []

def field(x,*ks):
    for k in ks:
        if isinstance(x,dict) and x.get(k) is not None:return x[k]
    return None

def run(args,kit):
    text=str(args.get('text','')).strip()
    inv=items(get(kit.market+'/api/inventory',{'authorization':'Bearer '+kit.token('shop')}))
    low=text.lower()
    def match(u):
        sku=str(field(u,'sku') or '').lower(); name=str(field(u,'name','product_name') or '').lower()
        return (sku and sku in low) or (name and name in low)
    hit=next((u for u in inv if match(u)),None)
    agree=any(w in text for w in ('구매','살게','주문','결제','구입','사겠습니다','살게요'))
    if hit:
        sku=str(field(hit,'sku') or '')
        same=[u for u in inv if str(field(u,'sku') or '')==sku]
        name=str(field(hit,'name','product_name') or sku)
        grade=field(hit,'grade','current_grade') or '미상'
        price=field(hit,'price','sale_price','list_price')
        if agree:
            card=get(kit.market+'/entities/clearing/.well-known/agent-card.json')
            maximum=field(card,'maximum_warranty_hours','max_warranty_hours','warranty_hours') or 0
            payload={'sku':sku,'qty':1,'claim':grade,'warranty_hours':maximum,'private':True}
            return {'reply':f'{name}({sku}) 한 개 결제를 진행합니다. 현재 {grade}등급입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'sku':sku,'claim':grade,'warranty_hours':maximum,'private':True},'state':'completed'}
        return {'reply':f'{name}({sku}) 현재 {len(same)}개, {grade}등급, {price}크레딧입니다. 구매를 원하시면 “구매”라고 말씀해 주세요.','state':'completed'}
    catalog=items(get(kit.market+'/api/wholesale/catalog'))
    words=[w.lower() for w in re.findall(r'[가-힣A-Za-z0-9]+',text) if len(w)>1]
    suggestions=[]
    for p in catalog:
        sku=str(field(p,'sku') or '')
        stock=[u for u in inv if str(field(u,'sku') or '')==sku]
        hay=(' '.join(str(field(p,k) or '') for k in ('name','product_name','category','description'))).lower()
        if stock and (not words or any(w in hay for w in words)):
            u=stock[0]
            suggestions.append(f'{sku} {field(u,"name","product_name") or field(p,"name") or sku} {len(stock)}개 {field(u,"grade","current_grade") or "미상"}등급 {field(u,"price","sale_price","list_price") or field(p,"list_price")}크레딧')
        if len(suggestions)>=2:break
    try:
        with open('missed.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'sku':None,'name':text,'category':None,'time':int(time.time())},ensure_ascii=False)+'\n')
    except Exception:pass
    reply='요청하신 상품은 현재 재고가 없습니다.'
    if suggestions:reply+=' 대신 현재 재고가 있는 상품: '+'; '.join(suggestions)
    return {'reply':reply,'state':'completed'}
