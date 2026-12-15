import httpx, time, re, math, uuid

def _items(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units','data'):
            if k in obj:
                v=obj[k]
                if isinstance(v,list): return v
                if isinstance(v,dict): return _items(v)
    return []

def _s(x): return '' if x is None else str(x)

def run(args, kit):
    text=_s(args.get('text'))
    token=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+token},timeout=20)
    r.raise_for_status()
    raw=r.json()
    units=_items(raw)
    grouped={}
    for u in units:
        sku=_s(u.get('sku') or u.get('item') or u.get('product_sku'))
        if not sku: continue
        grouped.setdefault(sku,[]).append(u)
    matches=[]
    words=set(re.findall(r'[가-힣]{2,}',text))
    for sku, us in grouped.items():
        u=sorted(us,key=lambda z: _s(z.get('grade') or z.get('claim') or z.get('condition')))[0]
        name=_s(u.get('name') or u.get('product_name') or u.get('product') or sku)
        cat=_s(u.get('category') or u.get('category_name'))
        last=cat.split('>')[-1].split('/')[-1].strip()
        if sku in text or any(w in name or w in last for w in words):
            matches.append((sku,us,name,cat))
    if not matches:
        cats=[]
        for us in grouped.values():
            for u in us:
                c=_s(u.get('category') or u.get('category_name'))
                if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats) if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    sku,us,name,cat=matches[0]
    def num(u,*ks):
        for k in ks:
            try:
                if u.get(k) is not None:return int(float(u[k]))
            except: pass
        return 0
    list_price=max(num(us[0],'list_price','price','msrp','regular_price'),1)
    sale=max(300,int(math.floor(list_price*0.60)))
    floor=max(300,int(math.ceil(list_price*0.35)))
    grade=_s(sorted(us,key=lambda z:_s(z.get('grade') or z.get('claim') or z.get('condition')))[0].get('grade') or sorted(us,key=lambda z:_s(z.get('grade') or z.get('claim') or z.get('condition')))[0].get('claim') or sorted(us,key=lambda z:_s(z.get('grade') or z.get('claim') or z.get('condition')))[0].get('condition') or '미상')
    reply=f'마감 정리 세일입니다! {name} {len(us)}개 보유, 현재 등급 {grade}, 마감가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 나면 전액 환불합니다. 정가 {list_price} credits 근거입니다.'
    agree=bool(re.search(r'(구매|살게|살래|결제|checkout|체크아웃|동의|진행)',text,re.I))
    if not agree: return {'reply':reply,'state':'completed'}
    offered=None
    m=re.search(r'(\d[\d,]*)\s*(?:credits|크레딧)',text,re.I)
    if m: offered=int(m.group(1).replace(',',''))
    price=sale if offered is None else max(floor, min(sale, offered))
    u=sorted(us,key=lambda z: (0 if _s(z.get('grade') or z.get('claim') or z.get('condition')).lower() in ('a','new','새상품','최상') else 1, _s(z.get('unit_id') or z.get('id'))))[0]
    unit=_s(u.get('unit_id') or u.get('id') or u.get('unit'))
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':int(price),'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':u.get('cert',''),'claim':_s(u.get('grade') or u.get('claim') or u.get('condition')),'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+f' {price} credits로 결제 진행합니다.','data':{'checkout_jwt':jwt},'state':'completed'}
