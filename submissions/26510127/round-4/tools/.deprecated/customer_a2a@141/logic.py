import httpx, time, uuid, re

def _items(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units','products'):
            if isinstance(obj.get(k), list): return obj[k]
    return []

def _get(x,*ks,default=None):
    if isinstance(x,dict):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
    return default

def _words(s):
    return set(re.findall(r'[가-힣]{2,}', str(s or '')))

def run(args, kit):
    text=str(args.get('text',''))
    url=kit.market.rstrip('/')+'/api/inventory'
    headers={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(url,headers=headers,timeout=15)
    r.raise_for_status()
    inv=r.json()
    units=_items(inv)
    # normalize only units that are currently in stock
    available=[]
    for u in units:
        status=str(_get(u,'status','state',default='in_stock')).lower()
        qty=_get(u,'qty','quantity',default=1)
        try: qty=int(qty)
        except: qty=1
        if status in ('sold','out','out_of_stock','reserved','broken') or qty<=0: continue
        available.append(u)
    matches=[]
    query=text.lower()
    for u in available:
        sku=str(_get(u,'sku','item','product_sku',default=''))
        name=str(_get(u,'product_name','name','title',default=''))
        cat=str(_get(u,'category','category_name',default=''))
        last=cat.split('/')[-1].split('>')[-1].strip()
        tokens={w.lower() for w in (_words(name)|_words(last))}
        if sku.lower() in query or any(w in query for w in tokens): matches.append(u)
    if not matches:
        cats=[]
        for u in available:
            c=str(_get(u,'category','category_name',default=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'입니다.' ,'state':'completed'}
    u=matches[0]
    sku=str(_get(u,'sku','item','product_sku',default=''))
    name=str(_get(u,'product_name','name','title',default=sku))
    grade=str(_get(u,'grade','condition','claim',default=''))
    list_price=int(_get(u,'list_price','price','msrp',default=0))
    sale=max(300,int(list_price*0.60))
    low=max(300,int(list_price*0.35))
    qty=sum(int(_get(x,'qty','quantity',default=1) or 1) for x in matches if str(_get(x,'sku','item','product_sku',default=''))==sku)
    agree=bool(re.search(r'(구매|살게|결제|checkout|체크아웃|동의|진행)',text,re.I))
    base=f'{name} {qty}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree: return {'reply':base+' 원하시면 결제를 진행해 주세요.','state':'completed'}
    same=[x for x in matches if str(_get(x,'sku','item','product_sku',default=''))==sku]
    same.sort(key=lambda x: str(_get(x,'grade','condition','claim',default='')))
    unit=same[0]
    uid=_get(unit,'unit','unit_id','id')
    cert=_get(unit,'cert',default=None)
    claim=_get(unit,'grade','condition','claim',default='')
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':uid,'cert':cert,'claim':claim,'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':base+' 결제용 서명을 발급했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}
