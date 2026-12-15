import time, uuid, re, httpx

def _items(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units','data'):
            if k in obj and isinstance(obj[k], (list,dict)): return _items(obj[k])
    return []

def _s(x): return str(x or '')

def _price(item):
    for k in ('list_price','price','listPrice','msrp'):
        try:
            if item.get(k) is not None: return int(item[k])
        except: pass
    return 0

def run(args, kit):
    text=_s(args.get('text'))
    token=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+token},timeout=20)
    r.raise_for_status(); raw=r.json(); rows=_items(raw)
    grouped={}
    for x in rows:
        if not isinstance(x,dict): continue
        qty=int(x.get('quantity',x.get('qty',1)) or 0)
        if x.get('in_stock') is False or x.get('sold') is True or qty<=0: continue
        sku=_s(x.get('sku') or x.get('item') or x.get('id'))
        if not sku: continue
        grouped.setdefault(sku,[]).append(x)
    found=[]
    for sku,units in grouped.items():
        x=units[0]
        name=_s(x.get('product_name') or x.get('name') or x.get('product'))
        cat=_s(x.get('category') or x.get('category_name'))
        tail=cat.split('/')[-1].split('>')[-1].strip()
        words=set(re.findall(r'[가-힣]{2,}',name+' '+tail))
        if sku in text or any(w in text for w in words): found.append((sku,units,name,cat))
    if not found:
        cats=[]
        for units in grouped.values():
            x=units[0]; c=_s(x.get('category') or x.get('category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    sku,units,name,cat=found[0]; first=sorted(units,key=lambda x: str(x.get('grade') or x.get('current_grade') or ''))[0]
    listp=_price(first); sale=max(300,(listp*60)//100); low=max(300,(listp*35)//100)
    grade=_s(first.get('grade') or first.get('current_grade') or '미기재')
    qty=sum(int(u.get('quantity',u.get('qty',1)) or 0) for u in units)
    agree=bool(re.search(r'(구매|살게|결제|checkout|체크아웃|동의|주세요|주문)',text,re.I))
    reply=f'마감 정리 세일입니다! {name} {qty}개, 현재 등급 {grade}, 정가 {listp} credits, 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 결제 전액을 환불합니다.'
    if not agree: return {'reply':reply}
    unit=first; uid=_s(unit.get('unit') or unit.get('unit_id') or unit.get('id'))
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':uid,'claim':grade,'warranty_hours':72,'private':True}
    if 'cert' in unit and unit['cert'] is not None: payload['cert']=unit['cert']
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제 진행을 위해 checkout 정보를 발급했습니다.','data':{'checkout_jwt':jwt}}
