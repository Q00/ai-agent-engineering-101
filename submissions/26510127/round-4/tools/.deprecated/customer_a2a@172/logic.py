import json, re, time, urllib.parse, httpx

def _units(obj):
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units','data'):
            if k in obj:
                x = obj[k]
                if isinstance(x, list): return x
                if isinstance(x, dict):
                    r=[]
                    for sku,v in x.items():
                        if isinstance(v,list):
                            for u in v:
                                if isinstance(u,dict):
                                    q=dict(u); q.setdefault('sku',sku); r.append(q)
                        elif isinstance(v,dict):
                            q=dict(v); q.setdefault('sku',sku); r.append(q)
                    if r:return r
        r=[]
        for v in obj.values(): r += _units(v)
        return r
    if isinstance(obj,list):
        r=[]
        for v in obj:r += _units(v)
        return r
    return []

def _s(x): return str(x or '')
def _get(d,*ks):
    for k in ks:
        if k in d and d[k] is not None:return d[k]
    return None

def run(args, kit):
    text=_s(args.get('text'))
    token=kit.token('shop')
    h={'authorization':'Bearer '+token}
    r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20)
    inv=r.json()
    us=_units(inv)
    words=set(re.findall(r'[가-힣A-Za-z0-9]{2,}',text))
    matches=[]
    for u in us:
        name=_s(_get(u,'product_name','name','product','title'))
        cat=_s(_get(u,'category','category_name'))
        sku=_s(_get(u,'sku','item','id'))
        last=cat.split('>')[-1].strip().split('/')[-1].strip()
        if sku and sku in text or any(w in name or w in last for w in words): matches.append(u)
    if not matches:
        cats=[]
        for u in us:
            c=_s(_get(u,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(' · '.join(cats) if cats else '없음')+'.','state':'completed'}
    u=matches[0]
    sku=_s(_get(u,'sku','item','id'))
    same=[x for x in us if _s(_get(x,'sku','item','id'))==sku]
    grade=_s(_get(u,'grade','current_grade','condition')) or '미지정'
    name=_s(_get(u,'product_name','name','product','title')) or sku
    listp=int(float(_get(u,'list_price','price','retail_price','msrp') or 0))
    sale=max(300,int(listp*0.60))
    floor=max(300,int(listp*0.35))
    agree=bool(re.search(r'(구매|살게|사겠습니다|결제|checkout|체크아웃|동의|진행)',text,re.I))
    pm=re.search(r'(?:가격|금액|price)\s*[:=]?\s*(\d+)',text,re.I)
    price=int(pm.group(1)) if pm else sale
    reply=f'마감 정리 세일입니다! {name} {len(same)}개 보유, 현재 등급 {grade}, 마감 세일가는 {sale} credits입니다(정가 {listp} credits). 새 상품이어도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다.'
    if agree:
        if price<floor or price>sale:return {'reply':reply+f' 결제 가능 금액은 {floor}~{sale} credits입니다.','state':'input_required'}
        unit=sorted(same,key=lambda x:_s(_get(x,'grade','current_grade','condition')))[0]
        payload={'id':f'{kit.name}-{int(time.time()*1000)}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':args.get('task_id') or f'task-{int(time.time()*1000)}','currency':'credits','iat':int(time.time()),'unit':_get(unit,'unit','unit_id','id'),'cert':_get(unit,'cert') or '','claim':_get(unit,'grade','current_grade','condition') or '','warranty_hours':72,'private':True}
        jwt=kit.sign_jwt(payload,'shop')
        return {'reply':reply+' 결제용 checkout을 발급했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}
    return {'reply':reply+' 구매를 원하시면 “구매할게요” 또는 checkout을 요청해 주세요.','state':'input_required'}