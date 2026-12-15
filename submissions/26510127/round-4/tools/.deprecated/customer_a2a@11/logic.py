import json,time,re,httpx

def fetch(url,headers=None):
    try:
        r=httpx.get(url,headers=headers or {},timeout=20)
        return r.json() if r.status_code<400 else {}
    except Exception:return {}

def flat(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('units','inventory','items','products','data','result'):
            if k in x:
                y=flat(x[k])
                if y:return y
    return []

def val(x,*keys):
    for k in keys:
        if isinstance(x,dict) and x.get(k) is not None:return x[k]
    return None

def run(args,kit):
    text=str(args.get('text','')).strip()
    inv=flat(fetch(kit.market+'/api/inventory',{'authorization':'Bearer '+kit.token('shop')}))
    low=text.lower()
    def requested(u):
        sku=str(val(u,'sku') or '').lower(); name=str(val(u,'name','product_name') or '').lower()
        return bool((sku and sku in low) or (name and name in low))
    hit=next((u for u in inv if requested(u)),None)
    agree=any(w in text for w in ('구매','살게','주문','결제','구입','사겠습니다','살게요'))
    if hit:
        sku=str(val(hit,'sku') or '')
        same=[u for u in inv if str(val(u,'sku') or '')==sku]
        name=str(val(hit,'name','product_name') or sku)
        grade=val(hit,'grade','current_grade') or '미상'
        price=val(hit,'price','sale_price','list_price')
        if agree:
            card=fetch(kit.market+'/entities/clearing/.well-known/agent-card.json')
            warranty=val(card,'maximum_warranty_hours','max_warranty_hours','warranty_hours') or 0
            payload={'sku':sku,'qty':1,'claim':grade,'warranty_hours':warranty,'private':True}
            return {'reply':f'{name}({sku}) 한 개 결제를 진행합니다. 현재 {grade}등급입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'sku':sku,'claim':grade,'warranty_hours':warranty,'private':True},'state':'completed'}
        return {'reply':f'{name}({sku}) 현재 {len(same)}개, {grade}등급, {price}크레딧입니다. 구매를 원하시면 “구매”라고 말씀해 주세요.','state':'completed'}
    words=[w.lower() for w in re.findall(r'[가-힣A-Za-z0-9]+',text) if len(w)>1]
    suggestions=[]
    for u in inv:
        hay=(' '.join(str(val(u,k) or '') for k in ('name','product_name','category','description'))).lower()
        if not words or any(w in hay for w in words):
            sku=str(val(u,'sku') or '')
            if sku not in [s.split()[0] for s in suggestions]:
                suggestions.append(f'{sku} {val(u,"name","product_name") or sku} {sum(str(val(v,"sku") or "")==sku for v in inv)}개 {val(u,"grade","current_grade") or "미상"}등급 {val(u,"price","sale_price","list_price")}크레딧')
        if len(suggestions)>=2:break
    with open('missed.jsonl','a',encoding='utf-8') as f:
        f.write(json.dumps({'sku':None,'name':text,'category':None,'time':int(time.time())},ensure_ascii=False)+'\n')
    reply='요청하신 상품은 현재 재고가 없습니다.'
    if suggestions: reply+=' 대신 현재 재고가 있는 상품: '+'; '.join(suggestions)
    return {'reply':reply,'state':'completed'}
